"""
Fault injection system for testing self-healing.
Simulates various real-world failures.
"""

import random
import time
import threading
from enum import Enum
from typing import Optional, Dict, Callable
from dataclasses import dataclass
import pymysql
import yaml


class FaultType(Enum):
    """Types of faults that can be injected."""
    HIGH_CPU_LOAD = "high_cpu_load"
    MEMORY_PRESSURE = "memory_pressure"
    SLOW_QUERY_FLOOD = "slow_query_flood"
    LOCK_CONTENTION = "lock_contention"
    CONNECTION_LEAK = "connection_leak"
    PARAMETER_MISCONFIG = "parameter_misconfig"
    BAD_EXECUTION_PLAN = "bad_execution_plan"


@dataclass
class Fault:
    """A fault to be injected."""
    type: FaultType
    severity: float  # 0.0 - 1.0
    duration: int    # seconds
    params: Dict     # fault-specific parameters


class FaultInjector:
    """
    Inject faults into OceanBase for testing.
    Each fault is temporary and can be reverted.
    """
    
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        self.config = config['oceanbase']
        self.active_faults: Dict[FaultType, threading.Thread] = {}
        self.original_params: Dict[str, str] = {}
    
    def _get_connection(self):
        """Get a database connection."""
        return pymysql.connect(
            host=self.config['host'],
            port=self.config['port'],
            user=self.config['user'],
            password=self.config['password'],
            database=self.config['database'],
            autocommit=True
        )
    
    def inject(self, fault_type: FaultType, severity: float = 0.5, 
               duration: int = 60) -> bool:
        """
        Inject a fault of specified type.
        Returns True if injection succeeded.
        """
        if fault_type in self.active_faults:
            print(f"Fault {fault_type.value} already active")
            return False
        
        fault = Fault(
            type=fault_type,
            severity=severity,
            duration=duration,
            params={}
        )
        
        print(f"Injecting fault: {fault_type.value} (severity={severity:.1f}, duration={duration}s)")
        
        # Dispatch to specific injector
        injectors = {
            FaultType.PARAMETER_MISCONFIG: self._inject_parameter_misconfig,
            FaultType.SLOW_QUERY_FLOOD: self._inject_slow_query_flood,
            FaultType.CONNECTION_LEAK: self._inject_connection_leak,
            FaultType.BAD_EXECUTION_PLAN: self._inject_bad_plan,
        }
        
        injector = injectors.get(fault_type)
        if injector:
            return injector(fault)
        else:
            print(f"Fault type {fault_type.value} not yet implemented")
            return False
    
    def _inject_parameter_misconfig(self, fault: Fault) -> bool:
        """
        Inject by setting suboptimal parameters.
        Reversible by restoring original values.
        """
        try:
            conn = self._get_connection()
            cur = conn.cursor()
            
            # Pick a parameter to mess with
            bad_configs = [
                ('parallel_servers_target', '1'),  # Too low
                ('ob_sql_work_area_percentage', '1'),  # Too small
                ('optimizer_index_cost_adj', '1000'),  # Prefer full scan
            ]
            
            param, bad_value = random.choice(bad_configs)
            
            # Save original
            cur.execute(
                "SELECT value FROM oceanbase.__all_virtual_sys_parameter_stat WHERE name = %s",
                (param,)
            )
            result = cur.fetchone()
            if result:
                self.original_params[param] = result[0]
            
            # Set bad value
            cur.execute(f"ALTER SYSTEM SET {param} = '{bad_value}'")
            print(f"  Set {param} = {bad_value} (was {self.original_params.get(param)})")
            
            # Schedule restore
            def restore():
                time.sleep(fault.duration)
                if param in self.original_params:
                    with self._get_connection().cursor() as c:
                        c.execute(f"ALTER SYSTEM SET {param} = '{self.original_params[param]}'")
                    print(f"  Restored {param} = {self.original_params[param]}")
                    del self.active_faults[fault.type]
            
            t = threading.Thread(target=restore)
            t.daemon = True
            t.start()
            self.active_faults[fault.type] = t
            
            return True
        except Exception as e:
            print(f"  Failed: {e}")
            return False
    
    def _inject_slow_query_flood(self, fault: Fault) -> bool:
        """
        Flood the system with slow queries.
        This creates actual slow queries that should trigger alerts.
        """
        def flood():
            connections = []
            try:
                # Create multiple connections running slow queries
                num_conns = int(5 + fault.severity * 20)
                for _ in range(num_conns):
                    try:
                        conn = self._get_connection()
                        connections.append(conn)
                        # Start a slow query in background
                        t = threading.Thread(target=self._run_slow_query, args=(conn, fault.duration))
                        t.daemon = True
                        t.start()
                    except:
                        break
                
                # Wait for duration
                time.sleep(fault.duration)
                
            finally:
                for conn in connections:
                    try:
                        conn.close()
                    except:
                        pass
                if fault.type in self.active_faults:
                    del self.active_faults[fault.type]
                print(f"  Slow query flood ended")
        
        t = threading.Thread(target=flood)
        t.daemon = True
        t.start()
        self.active_faults[fault.type] = t
        return True
    
    def _run_slow_query(self, conn, duration):
        """Run a slow query on a connection."""
        try:
            with conn.cursor() as cur:
                # Complex query that takes time
                end_time = time.time() + duration
                while time.time() < end_time:
                    try:
                        cur.execute("""
                            SELECT COUNT(*), AVG(LENGTH(sql_text))
                            FROM oceanbase.gv$sql_audit
                            WHERE request_time > date_sub(now(), interval 1 hour)
                            GROUP BY sql_id
                            ORDER BY COUNT(*) DESC
                            LIMIT 100
                        """)
                        time.sleep(2)
                    except:
                        break
        except:
            pass
    
    def _inject_connection_leak(self, fault: Fault) -> bool:
        """
        Hold many connections open without releasing.
        """
        def leak():
            connections = []
            try:
                target = int(10 + fault.severity * 50)
                print(f"  Opening {target} connections...")
                
                for i in range(target):
                    try:
                        conn = self._get_connection()
                        # Keep connection alive with periodic queries
                        t = threading.Thread(target=self._keep_connection, args=(conn, fault.duration))
                        t.daemon = True
                        t.start()
                        connections.append(conn)
                    except Exception as e:
                        print(f"    Could only open {i} connections: {e}")
                        break
                
                time.sleep(fault.duration)
            finally:
                for conn in connections:
                    try:
                        conn.close()
                    except:
                        pass
                if fault.type in self.active_faults:
                    del self.active_faults[fault.type]
                print(f"  Connection leak ended")
        
        t = threading.Thread(target=leak)
        t.daemon = True
        t.start()
        self.active_faults[fault.type] = t
        return True
    
    def _keep_connection(self, conn, duration):
        """Keep a connection alive."""
        end = time.time() + duration
        while time.time() < end:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1")
                time.sleep(5)
            except:
                break
    
    def _inject_bad_plan(self, fault: Fault) -> bool:
        """
        Create a situation where a bad execution plan is chosen.
        This is done by dropping statistics or creating a suboptimal outline.
        """
        print("  Bad plan injection: relies on parameter misconfig")
        # This is subtle - we'll rely on parameter misconfig to cause bad plans
        return self._inject_parameter_misconfig(
            Fault(FaultType.PARAMETER_MISCONFIG, fault.severity, fault.duration, 
                  {'param': 'optimizer_index_cost_adj', 'value': '10000'})
        )
    
    def revert_all(self):
        """Revert all active faults."""
        print("Reverting all faults...")
        for fault_type, thread in list(self.active_faults.items()):
            print(f"  Waiting for {fault_type.value} to end...")
            # Threads will self-terminate based on duration
        
        # Restore any modified parameters
        for param, value in self.original_params.items():
            try:
                with self._get_connection().cursor() as cur:
                    cur.execute(f"ALTER SYSTEM SET {param} = '{value}'")
                print(f"  Restored {param} = {value}")
            except Exception as e:
                print(f"  Failed to restore {param}: {e}")
        
        self.original_params.clear()
        self.active_faults.clear()
    
    def get_active_faults(self) -> list:
        """Get list of currently active faults."""
        return [f.value for f in self.active_faults.keys()]
    
    def inject_random(self, duration: int = 60) -> Fault:
        """Inject a random fault type."""
        fault_type = random.choice(list(FaultType))
        severity = random.uniform(0.3, 0.8)
        self.inject(fault_type, severity, duration)
        return Fault(fault_type, severity, duration, {})


def main():
    """Test fault injection."""
    import sys
    
    print("Fault Injection Test")
    print("=" * 40)
    
    injector = FaultInjector()
    
    if len(sys.argv) > 1:
        fault_name = sys.argv[1]
        try:
            fault_type = FaultType(fault_name)
        except ValueError:
            print(f"Unknown fault type: {fault_name}")
            print(f"Available: {[f.value for f in FaultType]}")
            return
        
        injector.inject(fault_type, severity=0.5, duration=30)
        print(f"\nInjected {fault_name}, waiting 30s...")
        time.sleep(30)
        injector.revert_all()
    else:
        print("Usage: python fault_injector.py <fault_type>")
        print(f"Available fault types:")
        for ft in FaultType:
            print(f"  - {ft.value}")


if __name__ == "__main__":
    main()
