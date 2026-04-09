# 进化指南

本文档指导Agent如何持续进化自愈系统的能力。

## 进化阶段

### 阶段1：基础感知（Week 1-2）

**目标**：实现基本的故障识别和简单响应

**核心任务**：
1. [ ] 实现 `diagnose()` 方法
   - 从告警推断故障类型
   - 基础模式匹配
   
2. [ ] 实现 `find_similar_cases()` 方法
   - 按故障类型匹配
   - 简单相似度计算

3. [ ] 实现 `select_action()` 基础版
   - 规则匹配：故障→操作
   - 每个故障类型1-2个策略

4. [ ] 实现 `record_success_case()`
   - 生成规范case文件
   - Git提交集成

**验证标准**：
- 能正确识别3种以上故障类型
- 成功案例能保存和加载
- 健康度提升 > 20分

**示例代码演进**：
```python
# 初始：硬编码映射
FAULT_ACTION_MAP = {
    "slow_query_flood": {"type": "flush_plan_cache"},
    "parameter_misconfig": {"type": "restore_default_params"}
}

# 进化：加入置信度
def diagnose(self, snapshot):
    alerts = [a.name for a in snapshot.alerts]
    
    if "SlowQueryRateHigh" in alerts and snapshot.metrics["cpu_usage"] > 80:
        return {
            "type": "slow_query_flood",
            "confidence": 0.85,
            "evidence": alerts
        }
    # ... 其他模式
```

---

### 阶段2：知识驱动（Week 3-4）

**目标**：案例积累驱动决策，实现经验复用

**核心任务**：
1. [ ] 改进相似度计算
   - 告警组合的Jaccard相似度
   - 指标模式匹配

2. [ ] 实现案例排序
   - 按成功率排序
   - 按时间衰减（新案例优先）

3. [ ] 实现策略组合
   - 多操作序列
   - 中间状态评估

4. [ ] 添加失败案例记录
   - 记录无效操作
   - 避免重复失败

**验证标准**：
- 案例库 > 20个成功案例
- 相似案例推荐准确率 > 70%
- 案例复用成功率 > 60%

**代码演进示例**：
```python
def find_similar_cases(self, diagnosis, top_k=3):
    cases = self.load_all_cases()
    
    scored = []
    for case in cases:
        score = self.similarity(case, diagnosis)
        if score > 0.6:
            # 加权：成功率 + 相似度 + 时效性
            final_score = score * case["success_rate"] * time_decay(case)
            scored.append((case, final_score))
    
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]

def select_action(self, diagnosis, snapshot, similar_cases):
    if similar_cases and similar_cases[0][1] > 0.8:
        # 高置信度复用
        return similar_cases[0][0]["actions"][0]
    
    #  fallback到规则
    return self.rule_based_select(diagnosis)
```

---

### 阶段3：因果推理（Week 5-6）

**目标**：理解故障因果链，实现精准干预

**核心任务**：
1. [ ] 构建因果图
   - 从案例提取因果关系
   - 根因 vs 症状区分

2. [ ] 实现干预点选择
   - 识别最佳干预点
   - 副作用评估

3. [ ] 添加效果预测
   - 操作前预估效果
   - 风险分级

4. [ ] 实现策略回滚
   - 无效时自动回退
   - 参数恢复原值

**验证标准**：
- 能识别级联故障的根因
- 根因干预成功率 > 80%
- 平均恢复时间 < 2分钟

**代码演进示例**：
```python
def build_causal_graph(self, snapshot):
    """
    构建当前状态的因果图
    """
    graph = CausalGraph()
    
    # 添加观测节点
    for alert in snapshot.alerts:
        graph.add_node(alert.name, type="symptom")
    
    # 基于知识添加因果边
    if "SlowQueryRateHigh" in graph and "CPUUsageHigh" in graph:
        graph.add_edge("SlowQueryRateHigh", "CPUUsageHigh")
    
    # 寻找根因（入度为0的节点）
    root_causes = graph.find_roots()
    return root_causes

def select_intervention(self, causal_graph):
    """
    选择最佳干预点
    """
    candidates = causal_graph.get_intervention_points()
    
    # 评分：效果 / 风险 / 成本
    for point in candidates:
        point.score = estimate_effect(point) / (risk(point) + cost(point))
    
    return max(candidates, key=lambda x: x.score)
```

---

### 阶段4：预测性自愈（Week 7-8）

**目标**：故障发生前预测并预防

**核心任务**：
1. [ ] 指标趋势分析
   - 滑动窗口统计
   - 异常检测算法

2. [ ] 预测模型
   - 简单阈值预警
   - 时序模式匹配

3. [ ] 预防性操作
   - 低风险预防操作
   - 预测性扩容建议

4. [ ] A/B测试框架
   - 对比不同策略
   - 持续优化

**验证标准**：
- 预测准确率 > 60%
- 预防性操作有效性 > 50%
- 故障发生率降低 > 30%

**代码演进示例**：
```python
def analyze_trends(self, metrics_history):
    """
    分析指标趋势，预测未来状态
    """
    predictions = {}
    
    for metric_name, values in metrics_history.items():
        # 简单线性趋势
        trend = calculate_trend(values)
        
        # 预测5分钟后
        predicted = values[-1] + trend * 5
        
        # 如果预测超过阈值，发出预警
        if predicted > THRESHOLDS[metric_name]:
            predictions[metric_name] = {
                "current": values[-1],
                "predicted": predicted,
                "time_to_breach": estimate_time_to_threshold(values, THRESHOLDS[metric_name])
            }
    
    return predictions

def predict_and_prevent(self):
    """
    预测性自愈主循环
    """
    trends = self.analyze_trends(self.metrics_history)
    
    for metric, prediction in trends.items():
        if prediction["time_to_breach"] < 300:  # 5分钟内
            # 选择预防性操作
            action = self.select_preventive_action(metric, prediction)
            if action["risk"] == "low":
                self.execute_preemptively(action)
```

---

### 阶段5：元学习（Week 9+）

**目标**：优化学习过程本身，实现自我改进

**核心任务**：
1. [ ] 诊断策略优化
   - 分析哪些诊断最有效
   - 自动优化诊断顺序

2. [ ] 探索vs利用平衡
   - epsilon-greedy策略
   - 上下文老虎机

3. [ ] 知识抽象
   - 从案例提取规则
   - 规则泛化

4. [ ] 自举验证
   - 模拟环境测试
   - 策略预验证

**验证标准**：
- 学习效率持续提升
- 实验成功率 > 70%
- 知识库自我完善

---

## 演进策略

### 小步快跑原则

```
每轮迭代只改一个点：
1. 识别当前最弱的环节（诊断/策略/知识）
2. 设计最小改进
3. 实验验证
4. 有效则保留，无效则回滚
5. 重复
```

### 实验设计原则

1. **单一变量**：每次只改一处
2. **对照实验**：保留baseline对比
3. **统计显著**：至少3次实验验证
4. **快速失败**：10分钟内判断有效性

### 代码演进模式

```python
# 模式1：从硬编码到配置
# Before
if fault_type == "slow_query":
    return {"type": "flush_cache"}

# After  
ACTIONS = load_from_knowledge_base()
return ACTIONS.get(fault_type, default_action)

# 模式2：从规则到学习
# Before
def diagnose(alerts):
    if "A" in alerts and "B" in alerts:
        return "type_X"

# After
def diagnose(alerts):
    # 先查知识库
    similar = find_similar_alert_patterns(alerts)
    if similar.confidence > 0.8:
        return similar.diagnosis
    
    # fallback到规则
    return rule_based_diagnose(alerts)

# 模式3：从单步到序列
# Before
action = select_action(diagnosis)
execute(action)

# After
action_sequence = plan_recovery(diagnosis)
for action in action_sequence:
    execute(action)
    if evaluate() == "success":
        break
```

---

## 常见陷阱

### 1. 过度拟合测试集

**问题**：只在特定故障类型上优化
**解决**：定期注入随机故障，保持泛化能力

### 2. 策略冲突

**问题**：多个策略互相抵消
**解决**：添加策略兼容性检查

### 3. 知识库膨胀

**问题**：案例太多，检索变慢
**解决**：定期压缩、聚类、淘汰

### 4. 回滚失败

**问题**：操作后无法恢复原状
**解决**：所有变更前保存snapshot

---

## 成功指标

### 技术指标

| 指标 | 阶段1 | 阶段2 | 阶段3 | 阶段4 | 阶段5 |
|-----|-------|-------|-------|-------|-------|
| 故障识别准确率 | >60% | >70% | >80% | >85% | >90% |
| 平均恢复时间 | <5min | <3min | <2min | <1min | <30s |
| 案例复用率 | - | >40% | >60% | >70% | >80% |
| 预防成功率 | - | - | - | >40% | >60% |

### 业务指标

- 系统可用性提升
- DBA介入频率降低
- MTTR（平均修复时间）缩短

---

## 持续学习资源

### 你应该阅读的文档

1. OceanBase官方文档 - 参数调优指南
2. MySQL性能诊断 - 慢查询分析方法
3. 强化学习基础 - Q-learning, Bandits
4. 因果推断入门 - Judea Pearl的因果图

### 你可以参考的论文

1. "Self-Driving Database Management Systems"
2. "Learning-based Query Performance Prediction"
3. "Causal Inference for Recommendation"

### 你可以学习的开源项目

1. OtterTune - 数据库参数自动调优
2. CDBTune - 云数据库智能调优
3. SQLDiag - SQL诊断工具
