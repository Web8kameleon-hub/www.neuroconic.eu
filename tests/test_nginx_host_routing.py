from pathlib import Path


def test_spp_domains_have_a_dedicated_tls_virtual_host():
    config = (Path(__file__).parents[1] / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )

    host = "server_name scanprocessprint.com www.scanprocessprint.com;"
    assert config.count(host) == 2

    tls_server = config.rsplit("\nserver {", 1)[1]
    assert host in tls_server
    assert "proxy_pass http://lightning-spp:8080;" in tls_server
    assert "return 302 /ui-composer;" not in tls_server


def test_neurosonic_ui_redirect_stays_on_its_own_host():
    config = (Path(__file__).parents[1] / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )

    assert config.count("server_name neurosonic.eu www.neurosonic.eu;") == 2
    assert "return 302 /ui-composer;" in config
    assert "proxy_pass http://neurosonic_backend_pool/ui-composer;" in config
