"""
Environment preparation for OceanBase Healer.
Sets up connections and validates the environment.
"""

import os
import sys
import yaml
import pymysql
import requests
from urllib.parse import urljoin


def load_config(config_path="config.yaml"):
    """Load configuration from YAML file."""
    with open(config_path, 'r') as f:
        return yaml.safe_load(f)


def test_ob_connection(config):
    """Test OceanBase connection."""
    ob_config = config['oceanbase']
    try:
        conn = pymysql.connect(
            host=ob_config['host'],
            port=ob_config['port'],
            user=ob_config['user'],
            password=ob_config['password'],
            database=ob_config['database'],
            connect_timeout=5
        )
        with conn.cursor() as cur:
            cur.execute("SELECT version()")
            version = cur.fetchone()[0]
        conn.close()
        print(f"✓ OceanBase connected: {version}")
        return True
    except Exception as e:
        print(f"✗ OceanBase connection failed: {e}")
        return False


def test_prometheus_connection(config):
    """Test Prometheus connection."""
    prom_config = config['prometheus']
    try:
        url = urljoin(prom_config['url'], '/api/v1/status/buildinfo')
        resp = requests.get(url, timeout=prom_config['timeout'])
        if resp.status_code == 200:
            print(f"✓ Prometheus connected: {prom_config['url']}")
            return True
    except Exception as e:
        print(f"✗ Prometheus connection failed: {e}")
    return False


def setup_directories():
    """Create necessary directories."""
    dirs = ['knowledge/cases', 'knowledge/rules']
    for d in dirs:
        os.makedirs(d, exist_ok=True)
    print("✓ Directory structure ready")


def init_experiments_tsv():
    """Initialize experiments tracking file."""
    if not os.path.exists('experiments.tsv'):
        with open('experiments.tsv', 'w') as f:
            f.write("timestamp\tfault_type\tactions\thealth_before\thealth_after\tstatus\tdescription\n")
        print("✓ Created experiments.tsv")


def main():
    """Run all preparation steps."""
    print("=" * 50)
    print("OceanBase Healer - Environment Setup")
    print("=" * 50)
    
    # Load config
    config = load_config()
    print("\n[1/4] Loading configuration...")
    print(f"      OB Host: {config['oceanbase']['host']}")
    print(f"      Prometheus: {config['prometheus']['url']}")
    
    # Setup directories
    print("\n[2/4] Setting up directories...")
    setup_directories()
    init_experiments_tsv()
    
    # Test connections
    print("\n[3/4] Testing connections...")
    ob_ok = test_ob_connection(config)
    prom_ok = test_prometheus_connection(config)
    
    # Summary
    print("\n[4/4] Setup Summary")
    print("-" * 30)
    if ob_ok and prom_ok:
        print("✓ Environment ready!")
        print("\nNext steps:")
        print("  1. Review config.yaml")
        print("  2. Run: python heal.py")
        return 0
    else:
        print("✗ Environment setup incomplete")
        print("\nPlease fix connection issues and run again.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
