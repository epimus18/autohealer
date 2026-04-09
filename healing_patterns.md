# 自愈模式与策略

本文档汇总OceanBase常见故障的自愈策略，供Agent学习和扩展。

## 模式1：参数误配恢复

### 故障特征
- `parameter_misconfig` 被触发
- 性能突然下降但无明显硬件压力
- 特定类型查询受影响

### 诊断要点
```python
{
    "type": "parameter_misconfig",
    "confidence": 0.9,  # 告警明确时置信度高
    "root_cause": "parallel_servers_target设置过低",
    "evidence": [
        "告警：ParameterMisconfigDetected",
        "指标：QPS下降但CPU利用率低",
        "指标：平均响应时间增加"
    ]
}
```

### 恢复策略
```python
{
    "type": "set_parameter",
    "target": "parallel_servers_target",
    "value": "100",  # 恢复到合理值
    "reason": "当前值过低导致并行查询无法充分利用CPU"
}
```

### 参数推荐值参考

| 参数名 | 默认值 | 推荐范围 | 说明 |
|-------|-------|---------|------|
| parallel_servers_target | 64 | 50-200 | 根据CPU核数调整 |
| ob_sql_work_area_percentage | 5 | 5-20 | 复杂查询多可增大 |
| optimizer_index_cost_adj | 100 | 10-1000 | 越小越倾向索引 |
| optimizer_dynamic_sampling | 2 | 0-10 | 统计信息不准时增大 |

---

## 模式2：慢查询泛滥处理

### 故障特征
- `slow_query_flood` 被触发
- CPU利用率飙升
- 活跃连接数增加
- 大量会话处于"executing"状态

### 诊断要点
```python
{
    "type": "slow_query_flood",
    "confidence": 0.85,
    "root_cause": "计划缓存失效导致大量SQL重新硬解析",
    "evidence": [
        "告警：SlowQueryRateHigh",
        "指标：CPU > 80%",
        "指标：活跃连接数 > 正常值2倍",
        "OB内部：大量相似SQL在gv$sql_audit中"
    ]
}
```

### 恢复策略选项

**选项A：刷新计划缓存（快速见效）**
```python
{
    "type": "flush_plan_cache",
    "reason": "清除失效计划，让SQL重新生成有效计划"
}
```

**选项B：降低并行度（缓解CPU压力）**
```python
{
    "type": "set_parameter",
    "target": "parallel_servers_target",
    "value": "20",
    "reason": "减少并行度以降低CPU争用"
}
```

**选项C：Kill慢查询会话（紧急止血）**
```python
{
    "type": "kill_session",
    "target": "session_id_list",  # 执行时间最长的N个
    "reason": "终止消耗最多资源的慢查询"
}
```

### 策略选择逻辑
```python
def select_action_for_slow_queries(diagnosis, snapshot):
    # 如果有大量相似SQL → 可能是计划问题，刷新缓存
    if has_many_similar_sqls(snapshot):
        return {"type": "flush_plan_cache", ...}
    
    # 如果CPU极高且查询各异 → 降低并行度
    if snapshot.metrics['cpu_usage'] > 90:
        return {"type": "set_parameter", "target": "parallel_servers_target", ...}
    
    # 如果有少数几个超慢查询 → Kill它们
    if len(slow_queries) < 10 and max_time > 300:
        return {"type": "kill_session", "targets": [q.session_id for q in slow_queries[:5]]}
```

---

## 模式3：连接泄漏处理

### 故障特征
- `connection_leak` 被触发
- 连接数持续增长不回落
- 大量连接处于"Sleep"状态

### 诊断要点
```python
{
    "type": "connection_leak",
    "confidence": 0.8,
    "root_cause": "应用程序未正确关闭连接",
    "evidence": [
        "告警：ConnectionCountHigh",
        "指标：active_connections持续增长",
        "OB内部：大量Sleep状态的旧连接"
    ]
}
```

### 恢复策略
```python
{
    "type": "kill_session",
    "target": "sleeping_old_sessions",  # Sleep超过300秒的
    "reason": "清理泄漏的空闲连接"
}
```

---

## 模式4：执行计划劣化

### 故障特征
- `bad_execution_plan` 被触发
- 特定SQL突然变慢
- 其他查询正常

### 诊断要点
```python
{
    "type": "bad_execution_plan",
    "confidence": 0.9,
    "root_cause": "统计信息变化导致优化器选择错误计划",
    "evidence": [
        "告警：PlanRegressionDetected",
        "指标：特定SQL的P99延迟突增",
        "OB内部：该SQL的执行计划与昨日不同"
    ],
    "affected_sql_id": "ABC123DEF456"
}
```

### 恢复策略

**选项A：创建Outline绑定计划**
```python
{
    "type": "create_outline",
    "sql_text": "SELECT * FROM orders WHERE ...",
    "outline_text": "/*+ INDEX(orders idx_customer) */",
    "reason": "强制使用索引而非全表扫描"
}
```

**选项B：刷新统计信息**
```python
{
    "type": "gather_stats",
    "target_table": "orders",
    "reason": "更新统计信息让优化器重新选择"
}
```

---

## 模式5：CPU负载过高

### 故障特征
- `high_cpu_load` 被触发
- CPU利用率>80%持续
- 可能是慢查询或并发过高导致

### 诊断区分

**区分：是查询问题还是并发问题**
```python
def diagnose_cpu_issue(snapshot):
    if snapshot.metrics['qps'] < normal_qps * 0.5:
        # QPS下降但CPU高 → 慢查询
        return {"type": "slow_query_flood", ...}
    else:
        # QPS正常/高，CPU高 → 并发过高
        return {"type": "high_concurrency", ...}
```

### 恢复策略

**策略A：降低并行度**
```python
{
    "type": "set_parameter",
    "target": "parallel_servers_target",
    "value": "30",  # 降低
    "reason": "减少并行查询以降低CPU使用"
}
```

**策略B：启用资源隔离**
```python
{
    "type": "set_parameter",
    "target": "resource_hard_limit",
    "value": "80",  # 限制CPU使用
    "reason": "硬限制租户CPU使用"
}
```

---

## 复合模式：级联故障

### 典型场景
```
参数误配 → 慢查询增加 → CPU飙升 → 连接堆积 → 系统崩溃
```

### 诊断要点
- 多个告警同时触发
- 需要识别"根因"和"症状"
- 优先处理根因

### 处理优先级
1. **第一优先**：处理根因（如参数误配）
2. **第二优先**：缓解症状（如Kill慢查询）
3. **第三优先**：清理副作用（如Kill泄漏连接）

### 复合策略示例
```python
def handle_cascade_failure(snapshot):
    actions = []
    
    # 1. 如果是参数问题，先恢复参数
    if has_parameter_misconfig(snapshot.alerts):
        actions.append({
            "type": "set_parameter",
            "target": detect_misconfig_param(snapshot),
            "value": "default"
        })
    
    # 2. Kill最耗资源的几个查询（快速止血）
    top_queries = get_top_cpu_queries(snapshot, limit=3)
    actions.append({
        "type": "kill_session",
        "targets": [q.session_id for q in top_queries]
    })
    
    # 3. 刷新计划缓存
    actions.append({"type": "flush_plan_cache"})
    
    return actions
```

---

## 策略评估矩阵

| 策略 | 见效速度 | 风险等级 | 持久性 | 适用场景 |
|-----|---------|---------|-------|---------|
| 刷新计划缓存 | 快（秒级） | 低 | 临时 | 计划问题 |
| 调整参数 | 中（分钟） | 中 | 持久 | 配置问题 |
| Kill会话 | 快（秒级） | 中 | 临时 | 紧急止血 |
| 创建Outline | 慢（需分析） | 低 | 持久 | 特定SQL问题 |
| 刷新统计信息 | 慢（分钟） | 低 | 持久 | 统计信息不准 |

---

## 策略组合原则

1. **先治标后治本**：紧急Kill缓解症状，再调整参数解决根本
2. **小步验证**：每次只做一个变更，观察效果
3. **自动回滚**：无效的操作要回滚，避免叠加问题
4. **记录因果**：复合操作要记录每个步骤的效果
