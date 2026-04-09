# 知识库结构

本文档定义如何存储和检索自愈知识。

## 目录结构

```
knowledge/
├── README.md          # 知识库说明
├── cases/             # 成功案例
│   ├── case_20260115_143022.json
│   ├── case_20260116_091234.json
│   └── ...
└── rules/             # 专家规则
    ├── parameter_rules.json
    ├── diagnosis_rules.json
    └── action_rules.json
```

## 案例格式 (cases/*.json)

每个成功案例是一个JSON文件：

```json
{
  "case_id": "case_YYYYMMDD_HHMMSS",
  "timestamp": "2026-01-15T14:30:22+08:00",
  "version": "1.0",
  
  "fault": {
    "type": "slow_query_flood",
    "severity": 0.7,
    "duration_seconds": 300,
    "context": {
      "time_of_day": "14:30",
      "workload_type": "OLTP",
      "recent_changes": ["none"]
    }
  },
  
  "diagnosis": {
    "type": "slow_query_flood",
    "confidence": 0.92,
    "root_cause": "plan_cache_invalidation",
    "evidence": [
      {"type": "alert", "name": "SlowQueryRateHigh", "severity": "critical"},
      {"type": "metric", "name": "cpu_usage", "value": 85, "threshold": 80},
      {"type": "metric", "name": "active_connections", "value": 1200, "baseline": 500}
    ],
    "reasoning_chain": [
      "检测到SlowQueryRateHigh告警",
      "CPU使用率85%超过阈值",
      "活跃连接数是基线的2.4倍",
      "推断：计划缓存失效导致大量硬解析"
    ]
  },
  
  "actions": [
    {
      "step": 1,
      "type": "flush_plan_cache",
      "target": "global",
      "value": null,
      "reason": "清除失效计划缓存",
      "expected_outcome": "减少硬解析，降低CPU"
    },
    {
      "step": 2,
      "type": "set_parameter",
      "target": "parallel_servers_target",
      "value": "30",
      "reason": "降低并行度以减少争用",
      "expected_outcome": "CPU使用率下降"
    }
  ],
  
  "result": {
    "health_before": 45.0,
    "health_after": 88.0,
    "improvement": 43.0,
    "time_to_recovery_seconds": 45,
    "actions_effectiveness": {
      "flush_plan_cache": {"health_delta": 25, "time_seconds": 10},
      "set_parameter": {"health_delta": 18, "time_seconds": 35}
    }
  },
  
  "validated": true,
  "validation_method": "experiment",
  "times_reused": 3,
  "success_rate": 1.0
}
```

## 案例匹配算法

### 相似度计算

```python
def calculate_similarity(case, current_fault):
    """
    计算案例与当前故障的相似度分数 (0-1)
    """
    score = 0.0
    weights = {
        "fault_type": 0.4,      # 故障类型最重要
        "alert_pattern": 0.3,   # 告警组合
        "metric_pattern": 0.2,  # 指标模式
        "context": 0.1          # 上下文
    }
    
    # 1. 故障类型匹配
    if case["fault"]["type"] == current_fault["type"]:
        score += weights["fault_type"]
    
    # 2. 告警组合匹配 (Jaccard相似度)
    case_alerts = set(a["name"] for a in case["diagnosis"]["evidence"] if a["type"] == "alert")
    current_alerts = set(a.name for a in current_fault["alerts"])
    alert_sim = len(case_alerts & current_alerts) / len(case_alerts | current_alerts)
    score += weights["alert_pattern"] * alert_sim
    
    # 3. 指标模式匹配
    # 比较关键指标的相对变化（高/中/低）
    
    return score
```

### 检索逻辑

```python
def find_similar_cases(diagnosis, top_k=3, min_similarity=0.6):
    """
    检索最相似的案例
    """
    all_cases = load_all_cases()
    
    scored_cases = []
    for case in all_cases:
        sim = calculate_similarity(case, diagnosis)
        if sim >= min_similarity:
            scored_cases.append((case, sim))
    
    # 按相似度排序，返回top_k
    scored_cases.sort(key=lambda x: x[1], reverse=True)
    return scored_cases[:top_k]
```

## 规则格式 (rules/*.json)

### 参数规则

```json
{
  "rules": [
    {
      "id": "param_001",
      "name": "parallel_servers_target调整",
      "condition": {
        "metric": "cpu_usage",
        "operator": ">",
        "value": 80
      },
      "action": {
        "type": "set_parameter",
        "target": "parallel_servers_target",
        "value_formula": "current_value * 0.7"
      },
      "priority": 2,
      "description": "CPU高时降低并行度"
    }
  ]
}
```

### 诊断规则

```json
{
  "rules": [
    {
      "id": "diag_001",
      "name": "慢查询泛滥诊断",
      "patterns": {
        "required_alerts": ["SlowQueryRateHigh"],
        "metric_conditions": [
          {"metric": "cpu_usage", "operator": ">", "value": 70}
        ]
      },
      "conclusion": {
        "type": "slow_query_flood",
        "confidence": 0.85,
        "possible_causes": ["plan_cache_invalidation", "stats_stale", "bad_plan"]
      }
    }
  ]
}
```

## 知识积累流程

### 1. 实验成功时

```python
def on_experiment_success(fault, diagnosis, actions, result):
    # 1. 生成案例
    case = build_case(fault, diagnosis, actions, result)
    
    # 2. 保存到文件
    save_case(case)
    
    # 3. Git提交
    git_add(case_file)
    git_commit(f"Add case: {case['case_id']}")
    
    # 4. 更新索引
    update_case_index(case)
```

### 2. 案例重用跟踪

```python
def on_case_reused(case_id, new_result):
    """
    当案例被成功重用时更新统计
    """
    case = load_case(case_id)
    case["times_reused"] += 1
    
    # 更新成功率
    total = case["times_reused"]
    success = case["success_rate"] * (total - 1) + (1 if new_result else 0)
    case["success_rate"] = success / total
    
    save_case(case)
```

### 3. 案例淘汰

```python
def should_deprecate_case(case):
    """
    判断案例是否应该被淘汰
    """
    # 成功率太低
    if case["times_reused"] > 3 and case["success_rate"] < 0.5:
        return True
    
    # 太旧且未被重用
    age_days = (now() - case["timestamp"]).days
    if age_days > 90 and case["times_reused"] == 0:
        return True
    
    return False
```

## 知识库查询API

### 查询相似案例

```python
similar_cases = knowledge_base.query(
    fault_type="slow_query_flood",
    alerts=["SlowQueryRateHigh", "CPUUsageHigh"],
    min_confidence=0.6,
    limit=5
)
```

### 获取推荐操作

```python
recommendations = knowledge_base.recommend_actions(
    diagnosis={"type": "slow_query_flood"},
    strategy="best_success_rate"  # 或 "most_similar", "fastest_recovery"
)
```

### 学习模式提取

```python
# 从多个案例中提取通用模式
patterns = knowledge_base.extract_patterns(
    fault_type="slow_query_flood",
    min_cases=5
)
# 返回: {"common_actions": [...], "success_sequence": [...]}
```

## 知识库扩展建议

### 1. 添加因果图

将诊断从简单类型升级为因果链：

```json
{
  "causal_graph": {
    "root": "stats_ outdated",
    "chain": [
      {"node": "stats_outdated", "effect": "bad_plan_generated"},
      {"node": "bad_plan_generated", "effect": "slow_query"},
      {"node": "slow_query", "effect": "cpu_high"},
      {"node": "cpu_high", "effect": "connection_buildup"}
    ],
    "intervention_points": ["stats_outdated", "slow_query", "cpu_high"]
  }
}
```

### 2. 添加反模式（失败案例）

记录"不要做"的知识：

```json
{
  "case_id": "fail_20260115_143022",
  "type": "failure",
  "attempted_action": {"type": "set_parameter", "target": "parallel_max_servers", "value": "1000"},
  "failure_reason": "参数名错误，应该是parallel_servers_target",
  "lesson": "确认参数名在SAFE_PARAMETERS列表中"
}
```

### 3. 添加Workload特征

```json
{
  "workload_profile": {
    "type": "OLTP",
    "qps_pattern": "steady",
    "read_write_ratio": "80:20",
    "peak_hours": ["09:00-11:00", "14:00-16:00"]
  }
}
```
