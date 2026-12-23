def test_workspace_login_is_local_only(client):
    assert client.post('/api/v1/auth/workbench', json={'ticket':'x'*43}).status_code == 403


def test_production_workbench_requires_explicit_secure_integration():
    from app.core.config import Settings
    options = dict(app_env='production', cookie_secure=True, cookie_path='/heartlife/',
                   ecg_external_url='https://cloud.example/', ecg_api_base_url='http://127.0.0.1:8766',
                   ecg_client_secret='x'*40, ecg_cloud_workbench_login=True)
    assert Settings(**options).workbench_login_enabled
    for field, value in [('app_env','local'), ('cookie_secure',False), ('cookie_path','/'),
                         ('ecg_client_secret',''), ('ecg_cloud_workbench_login',False)]:
        assert not Settings(**{**options, field:value}).workbench_login_enabled
