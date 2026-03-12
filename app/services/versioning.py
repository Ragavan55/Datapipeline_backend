from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified
from app.models.models import Dataset, DataRow
from app.models.extended_models import DatasetVersion
from typing import Dict, Any, List
import json
import logging

logger = logging.getLogger(__name__)


class VersioningService:
    def __init__(self, db: Session):
        self.db = db

    def create_version(self, dataset: Dataset, description: str = None, created_by: str = None, activate: bool = True) -> DatasetVersion:
        """Create a snapshot version of the dataset"""
        # Get current version number
        latest = self.db.query(DatasetVersion).filter(
            DatasetVersion.dataset_id == dataset.id
        ).order_by(DatasetVersion.version_number.desc()).first()
        
        version_number = (latest.version_number + 1) if latest else 1

        # Get all rows (capture both parent and child data)
        rows = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).all()
        snapshot = [{"row_index": r.row_index, "parent_data": r.parent_data, "data": r.data} for r in rows]

        # Deactivate previous active version if this version should be active
        if activate and latest and latest.is_active:
            latest.is_active = False

        version = DatasetVersion(
            dataset_id=dataset.id,
            version_number=version_number,
            snapshot_data=snapshot,
            description=description,
            created_by=created_by,
            row_count=len(rows),
            is_active=activate
        )
        self.db.add(version)
        self.db.commit()
        self.db.refresh(version)
        logger.info(f"Created version {version_number} for dataset {dataset.id}: {description}")
        return version

    def rollback_to_version(self, dataset: Dataset, version_id: str, create_backup: bool = True):
        """Restore dataset to a previous version"""
        version = self.db.query(DatasetVersion).filter(
            DatasetVersion.id == version_id,
            DatasetVersion.dataset_id == dataset.id
        ).first()

        if not version:
            raise ValueError("Version not found")

        logger.info(f"Starting rollback to version {version.version_number} for dataset {dataset.id}")
        logger.info(f"Version has {len(version.snapshot_data)} rows in snapshot")

        # Create backup of current state before restoring (if requested)
        if create_backup:
            try:
                self.create_version(
                    dataset,
                    description=f"Backup before restoring to version {version.version_number}",
                    created_by="system",
                    activate=False  # Don't make this the active version
                )
                logger.info(f"Created backup before restoring dataset {dataset.id}")
            except Exception as e:
                logger.error(f"Failed to create backup before restore: {e}")
                # Continue with restore even if backup fails

        # Delete current data
        deleted_count = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).delete()
        logger.info(f"Deleted {deleted_count} existing rows")
        
        # Commit deletion immediately
        self.db.commit()
        logger.info(f"Committed deletion")

        # Restore from snapshot (restore both parent and child data)
        # Insert rows one by one to ensure proper tracking
        restored_count = 0
        batch_size = 1000
        batch = []
        
        for row_data in version.snapshot_data:
            row = DataRow(
                dataset_id=dataset.id,
                row_index=row_data["row_index"],
                parent_data=row_data.get("parent_data", row_data["data"]),
                data=row_data["data"]
            )
            batch.append(row)
            
            # Commit in batches for performance
            if len(batch) >= batch_size:
                self.db.bulk_save_objects(batch)
                self.db.commit()
                restored_count += len(batch)
                logger.info(f"Committed batch of {len(batch)} rows (total: {restored_count})")
                batch = []
        
        # Commit remaining rows
        if batch:
            self.db.bulk_save_objects(batch)
            self.db.commit()
            restored_count += len(batch)
            logger.info(f"Committed final batch of {len(batch)} rows (total: {restored_count})")

        # Update dataset metadata
        dataset.row_count = version.row_count
        self.db.add(dataset)
        self.db.commit()
        logger.info(f"Updated dataset row_count to {version.row_count}")
        
        # Mark this version as active
        self.db.query(DatasetVersion).filter(
            DatasetVersion.dataset_id == dataset.id
        ).update({"is_active": False}, synchronize_session=False)
        self.db.commit()
        
        version.is_active = True
        self.db.add(version)
        self.db.commit()
        
        logger.info(f"✅ Successfully restored dataset {dataset.id} to version {version.version_number} with {restored_count} rows")

        # Verify the restore worked
        verify_count = self.db.query(DataRow).filter(DataRow.dataset_id == dataset.id).count()
        logger.info(f"Verification: Database now has {verify_count} rows for dataset {dataset.id}")

        # Resync dynamic table so SQL operations work on restored data
        try:
            from app.services.dynamic_tables import DynamicTableService
            dyn_svc = DynamicTableService(self.db)
            if dyn_svc.has_dynamic_table(dataset.id):
                sync_result = dyn_svc.sync_table_with_datarows(dataset.id)
                if sync_result.get("success"):
                    logger.info(f"✅ Dynamic table resynced after restore: {sync_result.get('rows_synced')} rows")
                else:
                    logger.warning(f"⚠️ Dynamic table resync failed: {sync_result.get('error')}")
            else:
                # Recreate dynamic table from restored data
                create_result = dyn_svc.create_table_for_dataset(dataset.id, force_recreate=True)
                if create_result.get("success"):
                    logger.info(f"✅ Dynamic table recreated after restore: {create_result.get('rows_inserted')} rows")
                else:
                    logger.warning(f"⚠️ Dynamic table creation failed: {create_result.get('error')}")
        except Exception as e:
            logger.warning(f"⚠️ Could not resync dynamic table after restore: {e}")

    def restore_to_original(self, dataset: Dataset, create_backup: bool = True) -> int:
        """Restore dataset to first initial version (Version 1 - Initial upload)"""
        logger.info(f"Starting restore to original (Version 1) for dataset {dataset.id}")
        
        # Find Version 1 (the first initial dataset upload)
        first_version = self.db.query(DatasetVersion).filter(
            DatasetVersion.dataset_id == dataset.id,
            DatasetVersion.version_number == 1
        ).first()
        
        if not first_version:
            # Fallback: If no Version 1 exists, find the oldest version
            first_version = self.db.query(DatasetVersion).filter(
                DatasetVersion.dataset_id == dataset.id
            ).order_by(DatasetVersion.version_number.asc()).first()
        
        if not first_version:
            logger.error(f"No versions found for dataset {dataset.id}. Cannot restore to original.")
            raise ValueError("No initial version found. Dataset must have at least one version.")
        
        logger.info(f"Found Version {first_version.version_number} (ID: {first_version.id}) to restore as original")
        
        # Use rollback_to_version to restore to Version 1
        # This will create a backup automatically if create_backup=True
        self.rollback_to_version(dataset, first_version.id, create_backup=create_backup)
        
        # Return the row count from the restored version
        logger.info(f"✅ Successfully restored dataset {dataset.id} to original state (Version {first_version.version_number})")
        return first_version.row_count

    def list_versions(self, dataset_id: str) -> List[DatasetVersion]:
        """List all versions of a dataset"""
        return self.db.query(DatasetVersion).filter(
            DatasetVersion.dataset_id == dataset_id
        ).order_by(DatasetVersion.version_number.desc()).all()

    def compare_versions(self, version1_id: str, version2_id: str) -> Dict[str, Any]:
        """Compare two versions and return differences"""
        v1 = self.db.query(DatasetVersion).filter(DatasetVersion.id == version1_id).first()
        v2 = self.db.query(DatasetVersion).filter(DatasetVersion.id == version2_id).first()

        if not v1 or not v2:
            raise ValueError("Version not found")

        return {
            "version1": {
                "id": v1.id,
                "number": v1.version_number,
                "row_count": v1.row_count
            },
            "version2": {
                "id": v2.id,
                "number": v2.version_number,
                "row_count": v2.row_count
            },
            "row_count_diff": v2.row_count - v1.row_count
        }
