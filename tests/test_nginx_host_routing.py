from pathlib import Path


def _server_blocks_for(config: str, host_line: str) -> list[str]:
    blocks = []
    offset = 0
    while True:
        host_index = config.find(host_line, offset)
        if host_index < 0:
            return blocks
        start = config.rfind("\nserver {", 0, host_index)
        end = config.find("\nserver {", host_index)
        blocks.append(config[start : end if end >= 0 else len(config)])
        offset = host_index + len(host_line)


def test_lightning_hosts_use_only_the_release_managed_config():
    root = Path(__file__).parents[1]
    config = (root / "deploy" / "nginx.conf").read_text(encoding="utf-8")
    dockerfile = (root / "Dockerfile.frontend").read_text(encoding="utf-8")

    assert "scanprocessprint.com" not in config
    assert "proxy_pass http://lightning-spp:8080" not in config
    target = "/etc/nginx/conf.d/scanprocessprint.conf"
    assert f"cp /run/secrets/lightning_edge_config {target}" in dockerfile
    assert f"cp /edge-config/scanprocessprint.conf {target}" in dockerfile


def test_neurosonic_ui_redirect_is_scoped_to_its_own_host():
    config = (Path(__file__).parents[1] / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )
    host_line = "server_name neurosonic.eu www.neurosonic.eu;"
    blocks = _server_blocks_for(config, host_line)

    assert len(blocks) == 2
    https_block = next(block for block in blocks if "listen 443 ssl;" in block)
    assert "return 302 /dna-ui;" in https_block
    assert "proxy_pass http://neurosonic_backend_pool$request_uri;" in https_block
    assert "server_name _;" not in config


def test_longo_domain_routes_only_public_non_database_surfaces():
    config = (Path(__file__).parents[1] / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )
    blocks = _server_blocks_for(config, "server_name longo.clisonix.com;")

    assert len(blocks) == 2
    https_block = next(block for block in blocks if "listen 443 ssl;" in block)
    assert "set $longo_upstream http://longodb-prod:33333;" in https_block
    assert "proxy_pass $longo_upstream;" in https_block
    assert "location ~ ^/(v1|admin)/" in https_block
    assert "return 404;" in https_block
