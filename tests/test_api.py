def test_health_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "message" in response.json()


def test_list_datasets(client):
    response = client.get("/datasets")
    assert response.status_code == 200
    assert isinstance(response.json(), list)
