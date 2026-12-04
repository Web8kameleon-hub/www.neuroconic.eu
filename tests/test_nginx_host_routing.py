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


def test_spp_domains_route_to_lightning_spp():
    config = (Path(__file__).parents[1] / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )
    host_line = "server_name scanprocessprint.com www.scanprocessprint.com;"
    blocks = _server_blocks_for(config, host_line)

    assert len(blocks) == 2
    https_block = next(block for block in blocks if "listen 443 ssl;" in block)
    assert "proxy_pass http://lightning-spp:8080;" in https_block
    assert "return 302 /ui-composer;" not in https_block


def test_neurosonic_ui_redirect_is_scoped_to_its_own_host():
    config = (Path(__file__).parents[1] / "deploy" / "nginx.conf").read_text(
        encoding="utf-8"
    )
    host_line = "server_name neurosonic.eu www.neurosonic.eu;"
    blocks = _server_blocks_for(config, host_line)

    assert len(blocks) == 2
    https_block = next(block for block in blocks if "listen 443 ssl;" in block)
    assert "return 302 /ui-composer;" in https_block
    assert "proxy_pass http://neurosonic_backend_pool/ui-composer;" in https_block
    assert "server_name _;" not in config
