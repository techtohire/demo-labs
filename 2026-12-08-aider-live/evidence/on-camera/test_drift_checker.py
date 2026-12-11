import pytest
from drift_checker import compare_configs
from pathlib import Path

def test_edge01_drift():
    intended = Path('fixtures/rtr-edge-01.intended.cfg').read_text()
    running = Path('fixtures/rtr-edge-01.running.cfg').read_text()
    drift = compare_configs(intended, running)
    assert len(drift) == 7
    drift_text = '\n'.join(drift)
    assert '192.0.2.11' in drift_text
    assert '192.0.2.99' in drift_text
    assert '192.0.2.20' in drift_text
    assert 'GigabitEthernet0/0' in drift_text
    assert 'GigabitEthernet0/1' in drift_text
    assert '203.0.113.128' in drift_text
    assert '192.0.2.128' in drift_text

def test_core02_clean():
    intended = Path('fixtures/rtr-core-02.intended.cfg').read_text()
    running = Path('fixtures/rtr-core-02.running.cfg').read_text()
    drift = compare_configs(intended, running)
    assert drift == []
