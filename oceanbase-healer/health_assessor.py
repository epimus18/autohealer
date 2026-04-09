"""
Health assessment system for OceanBase.
Evaluates cluster health based on Prometheus alerts and metrics.
"""

import requests
import yaml
from urllib.parse import urljoin
from dataclasses import dataclass
from typing import List, Dict, Optional
from datetime import datetime


@dataclass
class Alert:
    """Represents a Prometheus alert."""
    name: str
    severity: str  # critical, warning, info
    state: str     # firing, pending
    labels: Dict
    annotations: Dict


@dataclass  
class HealthSnapshot:
    """Snapshot of system health."""
    timestamp: datetime
    score: float           # 0-100
    alerts: List[Alert]
    metrics: Dict          # Raw metrics
    details: Dict          # Additional context


class HealthAssessor:
    """
    Assess OceanBase cluster health.
    Simple scoring: start with 100, subtract weighted penalties for alerts.
    """
    
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path, 'r') as f:
            self.config = yaml.safe_load(f)
        self.prometheus_url = self.config['prometheus']['url']
        self.timeout = self.config['prometheus']['timeout']
        self.alert_weights = self.config.get('alert_weights', {})
    
    def get_active_alerts(self) -> List[Alert]:
        """Fetch active alerts from Prometheus Alertmanager."""
        alerts = []
        try:
            # Try Alertmanager API first
            url = urljoin(self.prometheus_url, '/api/v1/alerts')
            resp = requests.get(url, timeout=self.timeout)
            if resp.status_code == 200:
                data = resp.json().get('data', {}).get('alerts', [])
                for a in data:
                    alerts.append(Alert(
                        name=a.get('labels', {}).get('alertname', 'unknown'),
                        severity=a.get('labels', {}).get('severity', 'warning'),
                        state=a.get('state', 'firing'),
                        labels=a.get('labels', {}),
                        annotations=a.get('annotations', {})
                    ))
        except Exception as e:
            print(f"Warning: Could not fetch alerts: {e}")
        return alerts
    
    def query_metric(self, promql: str) -> Optional[float]:
        """Query a single metric value from Prometheus."""
        try:
            url = urljoin(self.prometheus_url, '/api/v1/query')
            resp = requests.get(url, params={'query': promql}, timeout=self.timeout)
            if resp.status_code == 200:
                result = resp.json().get('data', {}).get('result', [])
                if result:
                    return float(result[0]['value'][1])
        except Exception as e:
            print(f"Warning: Metric query failed: {e}")
        return None
    
    def get_key_metrics(self) -> Dict:
        """Fetch key OceanBase metrics."""
        metrics = {}
        
        # QPS
        metrics['qps'] = self.query_metric(
            'rate(ob_sysstat_sql_select_count[1m]) + '
            'rate(ob_sysstat_sql_insert_count[1m]) + '
            'rate(ob_sysstat_sql_update_count[1m]) + '
            'rate(ob_sysstat_sql_delete_count[1m])'
        ) or 0
        
        # Response time (P99)
        metrics['response_time_p99'] = self.query_metric(
            'ob_sysstat_sql_rt_us{stat="sql_rt_us_p99"}'
        ) or 0
        
        # Active connections
        metrics['active_connections'] = self.query_metric(
            'ob_sysstat_active_sessions'
        ) or 0
        
        # CPU usage
        metrics['cpu_usage'] = self.query_metric(
            '100 - avg(irate(node_cpu_seconds_total{mode="idle"}[5m])) * 100'
        ) or 0
        
        # Memory usage
        metrics['memory_usage'] = self.query_metric(
            '(node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes) / '
            'node_memory_MemTotal_bytes * 100'
        ) or 0
        
        return metrics
    
    def calculate_score(self, alerts: List[Alert], metrics: Dict) -> float:
        """
        Calculate health score (0-100).
        Start at 100, subtract weighted penalties.
        """
        score = 100.0
        
        # Penalize based on alerts
        for alert in alerts:
            if alert.state != 'firing':
                continue
            
            weight = self.alert_weights.get(alert.name, 5)
            
            # Severity multiplier
            if alert.severity == 'critical':
                multiplier = 2.0
            elif alert.severity == 'warning':
                multiplier = 1.0
            else:
                multiplier = 0.5
            
            score -= weight * multiplier
        
        # Penalize based on metrics
        if metrics.get('cpu_usage', 0) > 80:
            score -= 10
        if metrics.get('memory_usage', 0) > 80:
            score -= 10
        if metrics.get('active_connections', 0) > 1000:
            score -= 5
        
        return max(0.0, score)
    
    def assess(self) -> HealthSnapshot:
        """
        Perform a full health assessment.
        Returns a HealthSnapshot with score and details.
        """
        alerts = self.get_active_alerts()
        metrics = self.get_key_metrics()
        score = self.calculate_score(alerts, metrics)
        
        return HealthSnapshot(
            timestamp=datetime.now(),
            score=score,
            alerts=alerts,
            metrics=metrics,
            details={
                'num_alerts': len(alerts),
                'critical_alerts': sum(1 for a in alerts if a.severity == 'critical'),
                'warning_alerts': sum(1 for a in alerts if a.severity == 'warning'),
            }
        )
    
    def is_healthy(self, threshold: float = 80.0) -> bool:
        """Quick check if system is healthy."""
        snapshot = self.assess()
        return snapshot.score >= threshold


def main():
    """CLI to check health."""
    print("Checking OceanBase health...")
    assessor = HealthAssessor()
    snapshot = assessor.assess()
    
    print(f"\nHealth Score: {snapshot.score:.1f}/100")
    print(f"Time: {snapshot.timestamp}")
    
    if snapshot.alerts:
        print(f"\nActive Alerts ({len(snapshot.alerts)}):")
        for alert in snapshot.alerts:
            print(f"  [{alert.severity.upper()}] {alert.name}: {alert.state}")
    else:
        print("\nNo active alerts")
    
    print("\nKey Metrics:")
    for key, value in snapshot.metrics.items():
        print(f"  {key}: {value:.2f}")


if __name__ == "__main__":
    main()
