# OceanBase Healer - 智能自愈系统

这是一个让AI Agent通过试错学习来自愈OceanBase数据库的实验项目。

## 核心思想

就像autoresearch让AI自己改进神经网络一样，这个项目让AI自己学习如何修复数据库故障。

**你（Agent）的工作流程**：
1. 观察系统健康状态（Prometheus指标 + 告警）
2. 发现故障时，基于已有知识尝试恢复操作
3. 如果健康度改善 → 记录到知识库（Git提交）
4. 如果无效 → 回滚，尝试其他方法
5. 持续学习，积累自愈经验

---

## 项目结构

```
oceanbase-healer/
├── program.md              # 本文件 - 你的指导手册
├── config.yaml             # 连接配置（OceanBase + Prometheus）
├── heal.py                 # 唯一需要你修改的文件
├── experiments.tsv         # 实验记录（类似autoresearch的results.tsv）
├── knowledge/
│   ├── cases/              # 成功案例（每个一个JSON文件）
│   └── rules/              # 学到的规则（Markdown文件）
└── .git/                   # 知识库由Git管理
```

---

## 实验循环

### 初始化阶段（首次运行）

1. **读取配置**：`config.yaml` 包含OceanBase和Prometheus的连接信息
2. **检查环境**：确认能连接到OB和Prometheus
3. **创建分支**：`git checkout -b healer/$(date +%Y%m%d)`
4. **建立基线**：记录当前健康度作为基准

### 主循环（无限运行）

```
LOOP FOREVER:
    
    1. 监控阶段（等待故障）
       - 每10秒检查一次健康度
       - 如果健康度 < 80分，进入恢复模式
       - 或者：手动/自动触发故障注入
    
    2. 诊断阶段（理解问题）
       - 获取当前告警列表
       - 获取关键指标（QPS、延迟、连接数等）
       - 查看是否有相似的历史案例
    
    3. 决策阶段（选择行动）
       - 查询知识库：是否有处理过类似故障？
       - 选择恢复操作（参数调整、执行计划绑定等）
       - 如果没有经验，尝试常见修复手段
    
    4. 执行阶段（尝试修复）
       - 执行选定的恢复操作
       - 等待效果（给系统30-60秒响应时间）
       - 重新评估健康度
    
    5. 评估阶段（判断是否成功）
       - 健康度提升 > 10分 → 成功！
       - 健康度提升 < 10分 → 回滚，尝试其他方法
       - 健康度下降 → 立即回滚！
    
    6. 学习阶段（记录经验）
       - 如果成功：
         * 创建案例文件：knowledge/cases/case_$(timestamp).json
         * 更新学到的规则：knowledge/rules/
         * git add && git commit
       - 记录到experiments.tsv
    
    7. 回到监控阶段
```

---

## 健康度评分系统

健康度 = 100 - Σ(告警扣分) - Σ(指标扣分)

### 告警扣分（见config.yaml）

| 告警类型 | 权重 | 严重级别 |
|---------|------|---------|
| OceanBase_down | 50 | critical |
| OceanBase_disk_full | 30 | critical |
| OceanBase_high_latency | 20 | warning |
| OceanBase_slow_query | 10 | warning |
| OceanBase_cpu_high | 5 | warning |
| ... | ... | ... |

### 指标扣分

- CPU使用率 > 80%：-10分
- 内存使用率 > 80%：-10分
- 连接数 > 1000：-5分
- QPS低于基线50%：-15分

### 获取健康度（Python示例）

```python
from health_assessor import HealthAssessor

assessor = HealthAssessor()
snapshot = assessor.assess()
print(f"当前健康度: {snapshot.score}/100")
print(f"告警数: {len(snapshot.alerts)}")
print(f"指标: {snapshot.metrics}")
```

---

## 可执行的恢复操作

### 1. 参数调整（最常用）

修改OceanBase系统参数来优化性能。

**可调参数白名单**：
- `parallel_servers_target` - 并行执行目标（默认100，可调1-10000）
- `ob_sql_work_area_percentage` - SQL工作区内存占比（默认5%，可调1-100%）
- `optimizer_index_cost_adj` - 索引成本调整（默认100，调低倾向索引）
- `optimizer_dynamic_sampling` - 动态采样级别（0-11）
- `parallel_degree_policy` - 并行度策略（MANUAL/AUTO/LIMITED）

**执行方式**：
```python
from ob_connector import OBConnector

ob = OBConnector()
ob.set_parameter('parallel_servers_target', '200')
```

**常见场景**：
- CPU高 → 降低parallel_servers_target
- 内存不足 → 降低ob_sql_work_area_percentage
- 索引选择差 → 调整optimizer_index_cost_adj

### 2. 执行计划绑定（Outline）

当特定SQL执行计划变差时使用。

**执行方式**：
```python
# 为慢SQL创建优化的执行计划
ob.create_outline(
    sql_text="SELECT * FROM orders WHERE status = 'pending'",
    outline_text="/*+ INDEX(orders idx_status) PARALLEL(4) */"
)
```

**适用场景**：
- 单个SQL突然变慢
- 执行计划从索引扫描变成全表扫描
- 新统计信息导致计划变差

### 3. Plan Cache刷新

清除执行计划缓存，强制重新生成计划。

```python
ob.flush_plan_cache()
```

**适用场景**：
- 大量计划缓存失效
- 统计信息更新后计划未刷新

### 4. 会话管理

终止问题会话。

```python
# 获取活跃会话
sessions = ob.get_active_sessions()

# 终止长时间运行的会话
for s in sessions:
    if s.time > 300:  # 运行超过5分钟
        ob.kill_session(s.session_id)
```

**适用场景**：
- 连接泄漏
- 死锁会话
- 失控的长查询

---

## 知识库格式

### 成功案例（knowledge/cases/）

每个成功案例是一个JSON文件：

```json
{
  "case_id": "case_20250408_001",
  "timestamp": "2025-04-08T14:30:00",
  "ob_version": "4.2.1",
  
  "fault": {
    "type": "high_cpu_load",
    "signature": {
      "alerts": ["OceanBase_cpu_high", "OceanBase_slow_query"],
      "metrics_pattern": {
        "cpu_usage": ">80",
        "qps": "<baseline*0.7"
      }
    }
  },
  
  "diagnosis": {
    "root_cause": "并行度过高导致CPU争用",
    "evidence": ["parallel_servers_target=1000", "CPU使用率95%", "大量PX进程"]
  },
  
  "actions": [
    {
      "type": "set_parameter",
      "target": "parallel_servers_target",
      "value": "100",
      "reason": "降低并行度以减少CPU争用"
    }
  ],
  
  "result": {
    "health_before": 45,
    "health_after": 85,
    "recovery_time_seconds": 45,
    "side_effects": []
  },
  
  "causal_chain": "高并行度 → 大量并行进程 → CPU争用 → 响应延迟 → 降低并行度 → CPU下降 → 健康恢复",
  
  "validated": true,
  "success_count": 3
}
```

### 学到的规则（knowledge/rules/）

从多个案例中提取的通用规则：

```markdown
# 规则：CPU过高时的处理

## 触发条件
- 告警: OceanBase_cpu_high
- CPU使用率 > 80%

## 可能原因
1. 并行度过高 (parallel_servers_target过大)
2. 大量并发查询
3. 复杂查询缺少优化

## 推荐操作（按优先级）
1. 降低parallel_servers_target到默认值的一半
2. 检查并终止长时间运行的会话
3. 为慢查询创建outline

## 验证方法
- 操作后CPU应在2分钟内下降
- 健康度应提升至少10分

## 相关案例
- case_20250408_001
- case_20250408_003
```

---

## 实验记录（experiments.tsv）

使用制表符分隔，记录所有尝试：

```
timestamp	fault_type	actions	health_before	health_after	status	description
2025-04-08T10:00:00	high_cpu_load	set_parallel_servers_target_50	45	82	success	降低并行度有效
2025-04-08T10:30:00	memory_pressure	set_work_area_3	60	55	discard	效果不明显
2025-04-08T11:00:00	slow_query	create_outline	40	78	success	绑定执行计划成功
```

**Status说明**：
- `success` - 健康度提升>10分，已提交Git
- `partial` - 健康度提升5-10分，有效果但不显著
- `discard` - 健康度提升<5分或下降，已回滚
- `crash` - 操作失败或导致系统异常

---

## 你的工作范围

### 可以做的

1. **修改heal.py** - 这是唯一你修改的文件
   - 故障诊断逻辑
   - 恢复策略选择
   - 知识库查询和更新
   - 实验循环实现

2. **创建知识库文件** - 记录成功案例和规则

3. **Git操作** - 提交有效的知识

### 不能做的

1. **修改config.yaml** - 连接配置是固定的
2. **执行危险操作** - OBConnector会拦截DROP/DELETE等
3. **修改评估标准** - 健康度计算是固定的

---

## 实验预算

每个恢复尝试有**5分钟时间预算**：

- 0-30秒：诊断和决策
- 30-90秒：执行操作并等待效果
- 90-300秒：观察和验证

如果5分钟内健康度未改善，回滚并记录失败。

---

## 学习策略建议

### 早期阶段（知识库为空）

1. **系统性尝试**：
   - 针对每种故障类型，尝试所有可能的操作
   - 记录什么有效，什么无效

2. **常见模式优先**：
   - CPU高 → 调低并行度
   - 内存高 → 减少工作区
   - 慢查询 → 绑定执行计划

### 中期阶段（有一些知识）

1. **基于案例推理**：
   - 匹配当前故障特征与历史案例
   - 优先尝试之前成功的操作

2. **组合策略**：
   - 单一操作无效时，尝试组合
   - 先清缓存，再绑定计划

### 后期阶段（知识丰富）

1. **精细化调整**：
   - 根据严重程度调整参数值
   - 预测操作效果

2. **规则提炼**：
   - 从案例中提取通用规则
   - 减少试错次数

---

## 代码模板

heal.py的基本结构：

```python
"""
OceanBase Healer - 自愈Agent主程序
这是唯一需要你修改的文件
"""

import time
import json
from datetime import datetime
from health_assessor import HealthAssessor
from ob_connector import OBConnector
from fault_injector import FaultInjector


class HealerAgent:
    def __init__(self):
        self.assessor = HealthAssessor()
        self.ob = OBConnector()
        self.injector = FaultInjector()
        self.knowledge_base = []
        self.load_knowledge()
    
    def load_knowledge(self):
        """加载历史成功案例"""
        # TODO: 从knowledge/cases/加载所有JSON文件
        pass
    
    def diagnose(self, snapshot):
        """诊断故障原因"""
        # TODO: 分析告警和指标，确定故障类型
        return {
            'type': 'unknown',
            'confidence': 0.0,
            'possible_causes': []
        }
    
    def select_action(self, diagnosis, snapshot):
        """选择恢复操作"""
        # TODO: 
        # 1. 查询知识库，找相似案例
        # 2. 如果找到，复用成功经验
        # 3. 如果没找到，尝试通用策略
        return {
            'type': 'set_parameter',
            'target': 'parallel_servers_target',
            'value': '50'
        }
    
    def execute_action(self, action):
        """执行恢复操作"""
        # TODO: 根据action类型调用OBConnector
        pass
    
    def evaluate_result(self, health_before, health_after):
        """评估操作效果"""
        improvement = health_after - health_before
        if improvement > 10:
            return 'success'
        elif improvement > 0:
            return 'partial'
        else:
            return 'discard'
    
    def record_success(self, fault, actions, result):
        """记录成功案例到知识库"""
        # TODO: 
        # 1. 创建case文件
        # 2. git add && git commit
        pass
    
    def run_experiment(self, fault_type=None):
        """运行一次自愈实验"""
        # 1. 注入故障（如果是测试模式）
        if fault_type:
            self.injector.inject(fault_type)
        
        # 2. 记录初始状态
        snapshot = self.assessor.assess()
        health_before = snapshot.score
        print(f"初始健康度: {health_before}")
        
        # 3. 诊断
        diagnosis = self.diagnose(snapshot)
        print(f"诊断结果: {diagnosis}")
        
        # 4. 选择并执行操作
        action = self.select_action(diagnosis, snapshot)
        print(f"执行操作: {action}")
        self.execute_action(action)
        
        # 5. 等待并评估
        time.sleep(60)
        snapshot_after = self.assessor.assess()
        health_after = snapshot_after.score
        print(f"操作后健康度: {health_after}")
        
        # 6. 记录结果
        status = self.evaluate_result(health_before, health_after)
        print(f"结果: {status}")
        
        if status == 'success':
            self.record_success(fault_type, [action], {
                'health_before': health_before,
                'health_after': health_after
            })
        
        return status
    
    def run(self):
        """主循环"""
        print("OceanBase Healer 启动...")
        while True:
            # 监控模式：等待真实故障
            snapshot = self.assessor.assess()
            if snapshot.score < 80:
                print(f"检测到故障！健康度: {snapshot.score}")
                self.run_experiment()
            else:
                print(f"系统健康: {snapshot.score}/100")
            
            time.sleep(10)


if __name__ == "__main__":
    agent = HealerAgent()
    
    # 测试模式：注入随机故障
    # agent.run_experiment(fault_type='high_cpu_load')
    
    # 生产模式：监控真实故障
    agent.run()
```

---

## 成功标准

一个"好"的Agent应该能够：

1. **高成功率**：>70%的故障能被成功修复
2. **快速恢复**：平均恢复时间 < 3分钟
3. **知识积累**：案例库持续增长，规则越来越精炼
4. **泛化能力**：对未见过的故障类型也能尝试有效修复

---

## 现在开始

1. **检查环境**：`python prepare.py`
2. **查看配置**：确认config.yaml中的连接信息
3. **实现heal.py**：从上面的模板开始
4. **运行实验**：`python heal.py`
5. **观察学习**：查看experiments.tsv和知识库的增长

记住：你永远不应该停止。持续实验、持续学习、持续积累知识。
