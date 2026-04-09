# OceanBase Healer - Agent 程序指南

这是供AI Agent阅读的元文档。通过阅读本指南，你将理解如何自主进化OceanBase自愈系统的能力。

## 核心理念

这是一个**自进化**的系统：
- 你（AI Agent）阅读此文档，理解目标
- 你修改 `heal.py` 实现自愈逻辑
- 你运行实验，记录结果
- 你根据反馈持续改进

**目标**：让OceanBase集群在出现故障时自动诊断、自动恢复，并持续积累知识。

## 系统架构

```
                    ┌─────────────────────────────────────┐
                    │         AI Agent (You)              │
                    │  读取文档 → 修改代码 → 运行实验      │
                    └─────────────┬───────────────────────┘
                                  │
                    ┌─────────────▼───────────────────────┐
                    │           heal.py                   │
                    │  - 故障诊断逻辑                      │
                    │  - 知识库查询                        │
                    │  - 恢复策略选择                      │
                    │  - 实验循环                          │
                    └──────┬──────────────┬───────────────┘
                           │              │
          ┌────────────────▼──┐    ┌──────▼────────────┐
          │  HealthAssessor   │    │   FaultInjector   │
          │  - 健康度评分      │    │   - 故障注入(测试) │
          │  - 告警分析        │    └───────────────────┘
          │  - 指标采集        │
          └────────┬──────────┘
                   │
      ┌────────────▼────────────┐
      │      OBConnector        │
      │   - 执行恢复操作         │
      │   - 参数调整             │
      │   - Outline管理          │
      └─────────────────────────┘
```

## 你的职责

### 可以修改的文件
- **`heal.py`** — 唯一需要你修改的文件。包含故障诊断、策略选择、实验循环。

### 不可以修改的文件
- `health_assessor.py` — 健康评估，只读
- `fault_injector.py` — 故障注入，只读  
- `ob_connector.py` — OB连接器，只读
- `prepare.py` — 环境准备，只读

## 实验流程

### 1. 初始化

每次开始新实验前：

```bash
# 1. 创建实验分支
git checkout -b healer/$(date +%m%d)

# 2. 阅读当前代码状态
# - heal.py 当前实现了什么？
# - 有哪些TODO未实现？

# 3. 检查环境
python prepare.py
```

### 2. 实验循环

```
LOOP FOREVER:
    1. 分析当前heal.py的不足
    2. 提出改进想法（诊断/策略/知识库任一维度）
    3. 修改代码
    4. 测试：python heal.py --test <fault_type>
    5. 评估效果
    6. 如果有效 → git commit，保留改进
    7. 如果无效 → git reset，尝试其他思路
```

### 3. 评估标准

运行测试后会输出：

```
初始健康度: 45.0
诊断: {'type': 'slow_query_flood', ...}
选择操作: {'type': 'flush_plan_cache', ...}
操作后健康度: 82.0
评估结果: success
```

**成功标准**：
- `success`: 健康度提升 > 10 → 保留并记录知识
- `partial`: 健康度提升 > 5 → 保留
- `discard`: 健康度提升 ≤ 5 → 回滚
- `crash`: 代码崩溃 → 修复或放弃

### 4. 记录知识

成功案例自动保存到 `knowledge/cases/`：

```json
{
  "case_id": "case_20260115_143022",
  "timestamp": "2026-01-15T14:30:22",
  "fault": {"type": "slow_query_flood", "severity": 0.5},
  "diagnosis": {
    "type": "slow_query_flood",
    "confidence": 0.9,
    "root_cause": "大量复杂查询导致计划缓存失效",
    "evidence": ["cpu_usage spike", "active_sessions high"]
  },
  "actions": [
    {"type": "flush_plan_cache", "reason": "清除失效计划缓存"}
  ],
  "result": {"health_before": 45.0, "health_after": 82.0},
  "validated": true
}
```

同时记录到 `experiments.tsv`：
```
timestamp	fault_type	actions	health_before	health_after	status	description
2026-01-15T14:30:22	slow_query_flood	[{"type":"flush_plan_cache"}]	45.0	82.0	success	清除计划缓存解决慢查询泛滥
```

## 进化方向

### 阶段1：基础能力（当前）
- [ ] 实现诊断逻辑：匹配告警组合 → 故障类型
- [ ] 实现案例检索：相似故障 → 相似解决方案
- [ ] 实现基础策略：参数调整、计划刷新、会话管理

### 阶段2：因果推理
- [ ] 构建因果链：告警A + 指标B → 根因C
- [ ] 实现策略组合：多操作序列
- [ ] 风险评估：操作可能带来的副作用

### 阶段3：预测性自愈
- [ ] 趋势预测：从指标趋势预测即将发生的故障
- [ ] 预防性操作：故障发生前主动调整
- [ ] 学习能力：从失败案例中学习"什么不要做"

### 阶段4：元学习
- [ ] 诊断策略优化：如何更快更准地诊断
- [ ] 探索vs利用：何时尝试新策略，何时复用旧策略
- [ ] 知识抽象：从具体案例提取通用模式

## 关键设计原则

### 1. 安全优先
- 所有OB操作通过 `OBConnector` 执行
- 只允许修改 `SAFE_PARAMETERS` 列表中的参数
- 危险SQL被自动拦截

### 2. 可回滚
- 修改参数前保存原值
- 操作无效时自动回滚
- 所有变更可追溯

### 3. 知识驱动
- 每个成功案例都是知识积累
- 相似故障优先复用成功方案
- 案例按有效性排序

### 4. 持续进化
- 不要追求完美，追求持续改进
- 小步快跑，每个实验只改一点
- 从失败中学习同样重要

## 故障类型速查

| 故障类型 | 典型症状 | 常见恢复策略 |
|---------|---------|-------------|
| `parameter_misconfig` | QPS下降，响应时间增加 | 恢复参数默认值 |
| `slow_query_flood` | CPU飙升，活跃连接增加 | 刷新计划缓存 |
| `connection_leak` | 连接数持续增长 | Kill空闲会话 |
| `bad_execution_plan` | 特定SQL变慢 | 创建Outline绑定 |
| `high_cpu_load` | CPU使用率>80% | 降低并行度 |
| `memory_pressure` | 内存使用率>80% | 调整内存参数 |
| `lock_contention` | 大量锁等待 | Kill阻塞会话 |

## 参考文档

- `architecture.md` — 系统架构详解
- `healing_patterns.md` — 自愈模式与策略
- `knowledge_structure.md` — 知识库设计
- `evolution_guide.md` — 进化路径指南

## 开始你的第一次实验

1. 阅读 `heal.py` 中的TODO注释
2. 选择一个最简单的TODO实现（如`diagnose`方法）
3. 运行测试：`python heal.py --test parameter_misconfig`
4. 观察结果，记录到experiments.tsv
5. 如果有效 → git commit
6. 重复

**记住**：你是一个自主的研究者。不需要人类确认每一个步骤。持续实验，持续学习，直到被手动停止。
