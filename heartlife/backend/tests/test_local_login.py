def test_workspace_login_is_local_only(client):
    assert client.post('/api/v1/auth/workbench', json={'ticket':'x'*43}).status_code == 403
