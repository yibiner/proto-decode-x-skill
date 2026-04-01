# proto-decode-x-skill

用于 **protobuf / gRPC 二进制数据解码** 的 Skill，适合在**没有完整 `.proto` schema** 的情况下，对原始 payload 做结构化解析与逆向查看。

## 适用场景

在以下场景使用这个 skill：

- 解析 protobuf 二进制数据
- 解析 gRPC payload
- 把 hex、base64、Java 字节数组、Java 转义串转换后再做 protobuf 解码
- 逆向查看字段号、wire type、原始值与候选解释
- 需要按固定树形格式输出 protobuf 解码结果

## 特性

- 支持多种输入格式：`hex`、`base64`、Java 十进制数组、Java 转义串、二进制文件
- 按 protobuf wire format 解码：`VARINT`、`FIXED64`、`LENDELIM`、`FIXED32`
- 支持 gRPC 5 字节头识别
- 支持 length-delimited 消息流解析
- 支持嵌套 message 递归展开
- 支持 `VARINT / FIXED32 / FIXED64 / LENDELIM` 的多候选解释
- 提供固定的树形输出格式，便于阅读和对照

## 目录结构

```text
proto-decode-x-skill/
├── SKILL.md
├── reference.md
├── examples.md
├── scripts/
│   └── normalize_input.py
└── README.md
```

各文件作用：

- `SKILL.md`：主入口，定义触发条件、解码流程、输出约束
- `reference.md`：补充 protobuf wire format、候选解释规则、边界条件
- `examples.md`：常见输入与固定树形输出样例
- `scripts/normalize_input.py`：把 hex、base64、Java 字节数组、Java 转义串稳定转换为标准 hex
- `README.md`：项目说明与使用指引

## 脚本

为保证每次输入规范化都一致，skill 目录内提供：

- `scripts/normalize_input.py`

作用：

- 自动识别输入格式
- 转成 bytes
- 输出 pretty hex
- 作为后续 protobuf 解码的标准前置步骤

支持格式：

- `hex`
- `base64`
- Java 十进制数组
- Java 转义串

示例：

```bash
python3 scripts/normalize_input.py --input '8, 150, 1'
python3 scripts/normalize_input.py --input 'CJYB'
python3 scripts/normalize_input.py --input '\010\226\001' --hex-only
```

示例输出：

```json
{
  "input_format": "java-decimal-array",
  "byte_length": 3,
  "hex": "08 96 01"
}
```

## 输出风格

推荐使用固定树形格式输出，并在每行保留：

- 字段号
- wire type
- 原始值
- 候选解释

示例：

```text
field 1 (LENDELIM) raw=0a 25 ... | embedded message
└── field 1 (LENDELIM) raw=08 01 10 01 ... | embedded message
    ├── field 1 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
    ├── field 2 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
    ├── field 3 (VARINT) raw=2 | uint=2 | sint=1
    └── field 4 (LENDELIM) raw=35 63 32 66 ... | string="5c2faf3cf491-0131Q60X35E8G4EU"
└── field 2 (VARINT) raw=53 | uint=53 | sint=-27
└── field 3 (VARINT) raw=32 | uint=32 | sint=16
└── field 4 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
└── field 5 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
└── field 8 (VARINT) raw=53 | uint=53 | sint=-27
└── field 9 (VARINT) raw=111 | uint=111 | sint=-56
└── field 10 (VARINT) raw=37 | uint=37 | sint=-19
└── field 11 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
└── field 14 (VARINT) raw=930628 | uint=930628 | sint=465314
```

## 使用建议

- 先运行 `scripts/normalize_input.py`，再做 protobuf 解码
- 无 schema 时，不要把某个 wire type 直接当成唯一业务类型
- 优先输出“原始值 + 候选解释”
- 有 schema 时，再按 schema 类型收敛解释
- 若有未能消费的剩余字节，单独输出 `leftOver: <hex>`

## 参考资料

- 官方语法与语言规范：[Proto3 Language Guide](https://protobuf.dev/programming-guides/proto3/)
- 官方编码格式文档：[Encoding](https://protobuf.dev/programming-guides/encoding/)
- 本仓库技能说明：`SKILL.md`
- 补充规则：`reference.md`
- 使用样例：`examples.md`

## 说明

本 skill 是面向 Cursor / Claude Code Skills 的说明型技能包，不是 `protoc` 的替代品。其目标是帮助 agent 在缺少 schema 的情况下，尽可能稳定地对 protobuf 二进制数据做结构化解码与说明。
