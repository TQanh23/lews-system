import sys
import os

# Add repo root to path
sys.path.insert(0, os.path.abspath('.'))

def test_imports():
    print("Testing modular src package imports...")
    
    # Temporal
    from src.temporal.warning.detectors import wsr, w3_tilt
    print("  src.temporal: PASS")
    
    # IoT
    from src.iot.simulator.node_simulator import generate_simulated_node_stream
    from src.iot.ingestion.lora_parser import parse_lora_packet
    from src.iot.quality.qc_checks import check_stuck_sensor
    from src.iot.health.node_health import evaluate_node_health
    print("  src.iot: PASS")
    
    # Fusion
    from src.fusion.spatial_temporal.matrix_fusion import fuse, NODE_DEGRADED
    print("  src.fusion: PASS")
    
    # Dashboard
    # m16_2: app.py is now the Streamlit entry point (runs on import); check the pure data module instead
    from src.dashboard.data import pack_dir, verify
    assert len(verify(str(pack_dir()))) == 13, "m16_1 pack SHA256 check failed"
    print("  src.dashboard: PASS")
    
    # Functional check: test simulated IoT generator (m13_1: contract v2 long table, deviation D9)
    from src.iot.ingestion.contract_v2 import load_contract, validate_long_v2
    stream = generate_simulated_node_stream("Node_Sim_01", "2026-09-24T00:00:00Z", periods=6)
    assert stream["timestamp"].nunique() == 6
    assert "rotation_x" in set(stream["sensor"])
    assert not {"pressure", "displacement"} & set(stream["sensor"])
    assert stream["provenance"].iloc[0] == "SIMULATED_SENSOR"
    validate_long_v2(stream, load_contract())
    print("  IoT Synthetic Stream generator check: PASS")
    
    # Functional check: test fusion logic
    assert fuse("High", "High", False, True) == "DANGER"
    assert fuse("High", "UNKNOWN", False, False) == NODE_DEGRADED
    print("  Fusion & Warning Logic check: PASS")
    
    print("\nALL SRC MODULE IMPORT & FUNCTIONAL TESTS PASSED!")

if __name__ == '__main__':
    test_imports()
