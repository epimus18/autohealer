# OceanBase Healer 架构详解

本文档详细说明系统各组件的职责、交互协议和数据流。

## 组件职责

### 1. HealthAssessor (健康评估器)

**职责**：客观评估集群健康状态

**输入**：Prometheus + OceanBase内部表
**输出**：HealthSnapshot (健康快照)

**核心方法**：
```python
# 获取当前健康状态
snapshot = assessor.assess()  # → HealthSnapshot

# 快速检查
is_ok = assessor.is_healthy(threshold=80.0)  # → bool
```

**HealthSnapshot 结构**：
```python
@dataclass
class HealthSnapshot:
    timestamp: datetime      # 采样时间
    score: float            # 0-100，越高越健康
    alerts: List[Alert]     # 活跃告警列表
    metrics: Dict           # 关键指标值
    details: Dict           # 辅助信息
```

**评分逻辑**：
- 起始分数：100
- Critical告警：-10分
- Warning告警：-5分  
- Info告警：-2分
- CPU>80%：-10分
- 内存>80%：-10分
- 连接数>1000：-5分

**你（Agent）不需要修改此组件**，但需要理解其输出，作为诊断的输入。

---

### 2. FaultInjector (故障注入器)

**职责**：在测试环境注入可控故障

**故障类型**：

```python
class FaultType(Enum):
    HIGH_CPU_LOAD = "high_cpu_load"           # CPU负载
    MEMORY_PRESSURE = "memory_pressure"       # 内存压力
    SLOW_QUERY_FLOOD = "slow_query_flood"     # 慢查询泛滥
    LOCK_CONTENTION = "lock_contention"       # 锁争用
    CONNECTION_LEAK = "connection_leak"       # 连接泄漏
    PARAMETER_MISCONFIG = "parameter_misconfig"  # 参数配置错误
    BAD_EXECUTION_PLAN = "bad_execution_plan"    # 执行计划劣化
```

**使用方式**：
```python
injector = FaultInjector()

# 注入特定故障
injector.inject(FaultType.PARAMETER_MISCONFIG, severity=0.5, duration=60)

# 注入随机故障
injector.inject_random(duration=60)

# 恢复所有故障
injector.revert_all()
```

**你在测试时使用此组件**，但不需要修改它。

---

### 3. OBConnector (数据库连接器)

**职责**：封装所有与OceanBase的交互

**安全机制**：
- 白名单参数：`SAFE_PARAMETERS` 中只有特定参数可被修改
- SQL拦截：`DANGEROUS_KEYWORDS` 阻止危险操作
- 只读查询：默认只允许SELECT和ALTER SYSTEM SET

**核心操作**：

```python
with OBConnector() as ob:
    # 参数操作
    ob.set_parameter('parallel_servers_target', '50')
    value = ob.get_parameter('parallel_servers_target')
    
    # 计划管理
    ob.create_outline(sql_text, hint_text)
    ob.drop_outline(outline_name)
    ob.flush_plan_cache()
    
    # 会话管理
    sessions = ob.get_active_sessions()
    ob.kill_session(session_id)
    
    # 诊断信息
    slow_queries = ob.get_slow_queries(limit=10)
    plan = ob.get_query_plan(sql_text)
```

**可安全修改的参数**：
- `parallel_servers_target` — 并行度
- `ob_sql_work_area_percentage` — 工作区内存
- `optimizer_index_cost_adj` — 优化器成本调整
- `optimizer_dynamic_sampling` — 动态采样
- `_aggregation_optimization_settings` — 聚合优化
- `_nlj_batching_enabled` — NLJ批处理
- `parallel_degree_policy` — 并行度策略
- `cursor_sharing` — 游标共享

**你通过此组件执行恢复操作**，但不需要修改它。

---

### 4. HealerAgent (自愈Agent)

**职责**：系统的智能核心，由你实现

**当前结构**（在 `heal.py` 中）：

```python
class HealerAgent:
    def __init__(self):
        self.knowledge_base = []
        self.load_knowledge()
    
    def diagnose(self, snapshot) -> Dict:
        """诊断故障类型和根因"""
        # TODO: 实现诊断逻辑
        pass
    
    def find_similar_cases(self, diagnosis) -> List:
        """在知识库中找相似案例"""
        # TODO: 实现案例检索
        pass
    
    def select_action(self, diagnosis, snapshot, similar_cases) -> Dict:
        """选择恢复操作"""
        # TODO: 实现策略选择
        pass
    
    def execute_action(self, action) -> bool:
        """执行恢复操作"""
        # 调用OBConnector
        pass
    
    def evaluate_result(self, health_before, health_after) -> str:
        """评估操作效果"""
        # 已实现基础逻辑
        pass
    
    def record_success_case(self, fault, diagnosis, actions, result):
        """记录成功案例到知识库"""
        # TODO: 实现知识积累
        pass
    
    def run_experiment(self, fault_type=None) -> str:
        """运行一次自愈实验"""
        # 主实验流程
        pass
```

**这是你需要实现的文件。**

---

## 数据流

### 正常监控模式

```
┌─────────────┐
│ HealerAgent │◄────────────────────┐
└──────┬──────┘                     │
       │                            │
       ▼                            │
┌──────────────┐    ┌─────────┐     │
│HealthAssessor│───►│ diagnose│─────┤
└──────────────┘    └────┬────┘     │
                         │          │
                         ▼          │
                   ┌───────────┐    │
                   │select_action    │
                   └─────┬─────┘    │
                         │          │
                         ▼          │
                   ┌───────────┐    │
                   │  execute  │    │
                   │  (OBConn) │    │
                   └─────┬─────┘    │
                         │          │
                         ▼          │
                   ┌───────────┐    │
                   │  evaluate │────┘
                   └───────────┘
```

### 实验/测试模式

```
┌──────────────┐
│FaultInjector │◄── 注入故障
└──────┬───────┘
       │
       ▼
┌──────────────┐    ┌─────────────┐
│HealthAssessor│───►│HealerAgent  │───► 诊断 → 操作 → 评估
└──────────────┘    └─────────────┘
                           │
                           ▼
                    ┌─────────────┐
                    │ knowledge/  │───► 如果成功，保存案例
                    │ cases/*.json│
                    └─────────────┘
```

---

## 扩展点

如果你需要扩展系统，以下位置是自然的扩展点：

### 1. 新的恢复操作

在 `heal.py` 的 `select_action` 中添加新的操作类型：

```python
if diagnosis['type'] == 'new_fault_type':
    return {
        'type': 'new_action',
        'target': 'xxx',
        'value': 'yyy',
        'reason': '因为...'
    }
```

然后在 `execute_action` 中实现执行逻辑。

### 2. 新的诊断维度

在 `diagnose` 方法中添加新的分析：

```python
def diagnose(self, snapshot):
    # 现有分析...
    
    # 新增：分析指标趋势
    trend = self.analyze_trend(snapshot.metrics)
    if trend['cpu'] == 'rising_fast':
        return {'type': 'cpu_spike_predicted', ...}
```

### 3. 新的知识表示

如果你发现JSON不够表达复杂知识，可以扩展：

```python
# 当前：简单JSON
case = {
    "case_id": "xxx",
    "fault": {...},
    "actions": [...]
}

# 扩展：添加因果图
knowledge = {
    "case_id": "xxx",
    "causal_graph": {
        "root_cause": "memory_pressure",
        "effects": ["slow_query", "connection_buildup"],
        "interventions": ["increase_work_area"]
    }
}
```

---

## 与其他组件的关系

### 与Prometheus的关系
- HealthAssessor 查询 Prometheus 获取告警和指标
- 诊断时可以参考历史指标趋势（需要扩展）

### 与OceanBase系统表的关系
- OBConnector 查询内部表获取慢查询、会话、执行计划等
- 诊断时可以扩展查询更多内部视图

### 与Git的关系
- 成功案例通过Git提交持久化
- 实验分支管理实验历史
- 代码演进通过Git追踪
