# 知识库规范

这个目录存储OceanBase Healer学到的所有知识。

## 目录结构

```
knowledge/
├── README.md           # 本文件
├── cases/              # 成功案例
│   ├── case_001.json
│   ├── case_002.json
│   └── ...
└── rules/              # 提炼的规则
    ├── cpu_issues.md
    ├── memory_issues.md
    └── ...
```

## cases/ 成功案例

每个成功案例是一个独立的JSON文件，命名格式：`case_YYYYMMDD_NNN.json`

### 案例模板

```json
{
  "case_id": "case_20250408_001",
  "timestamp": "2025-04-08T14:30:00+08:00",
  "ob_version": "4.2.1",
  "git_commit": "abc1234",
  
  "fault": {
    "type": "high_cpu_load",
    "severity": "warning",
    "signature": {
      "alerts": ["OceanBase_cpu_high"],
      "metrics": {
        "cpu_usage": 92.5,
        "qps": 1500
      }
    }
  },
  
  "diagnosis": {
    "root_cause": "并行度过高",
    "evidence": ["parallel_servers_target=1000", "大量PX进程"]
  },
  
  "actions": [
    {
      "type": "set_parameter",
      "target": "parallel_servers_target",
      "value": "100",
      "reason": "降低并行度"
    }
  ],
  
  "result": {
    "health_before": 45.0,
    "health_after": 85.0,
    "recovery_time_seconds": 45
  },
  
  "causal_chain": "高并行度 → 大量并行进程 → CPU争用 → 降低并行度 → CPU下降 → 健康恢复",
  "validated": true,
  "success_count": 1
}
```

### 字段说明

| 字段 | 类型 | 说明 |
|-----|------|------|
| case_id | string | 唯一标识 |
| timestamp | string | ISO 8601格式时间 |
| ob_version | string | OceanBase版本 |
| fault.type | string | 故障类型 |
| fault.signature | object | 故障特征（告警+指标） |
| diagnosis.root_cause | string | 根因分析 |
| actions | array | 恢复操作序列 |
| result.health_before | float | 操作前健康度 |
| result.health_after | float | 操作后健康度 |
| causal_chain | string | 因果解释链 |
| validated | boolean | 是否经过验证 |
| success_count | int | 成功复用次数 |

## rules/ 规则文档

从多个案例中提取的通用规则，Markdown格式。

### 规则模板

```markdown
# 规则标题

## 触发条件
- 告警: XXX
- 指标: XXX > YYY

## 可能原因
1. 原因A
2. 原因B

## 推荐操作
1. 操作A（优先级：高）
2. 操作B（优先级：中）

## 验证方法
- 预期效果：XXX
- 时间窗口：XX秒

## 相关案例
- case_001
- case_003

## 备注
其他需要注意的事项
```

## 更新流程

1. **实验成功** → 创建case文件
2. **Git提交** → `git add knowledge/ && git commit -m "记录案例XXX"`
3. **积累案例** → 定期提炼通用规则
4. **更新规则** → 修改对应的rule文件

## 查询方式

Agent应该这样使用知识库：

1. **故障匹配**：根据当前告警和指标，找相似案例
2. **规则匹配**：根据告警类型，找对应规则
3. **操作排序**：按成功率排序候选操作

## 质量保证

- 案例必须包含完整的因果链
- 规则必须基于至少3个成功案例
- 定期清理过时案例（OB版本升级后）
