---
name: protobuf-decode
description: Decode protobuf wire-format payloads from hex, base64, Java decimal byte arrays, Java escape strings, or binary files into structured field-level results. Use when parsing, debugging, reverse-engineering, or inspecting protobuf/gRPC payloads, and in Chinese scenarios such as protobuf 解码、proto 二进制解析、gRPC 包解析、十六进制转 protobuf、Java 字节数组转 protobuf、protobuf 逆向、解析源数据为 protobuf 字段.
---

# Protobuf Decode

用于在**没有完整 `.proto` schema** 的情况下，把原始字节流解析成 protobuf 字段结构。

## 何时使用

在这些场景主动使用本 skill：

- 用户要求解析 protobuf 二进制、proto wire format、gRPC payload
- 用户提供 hex、base64、Java 字节数组、Java 转义串、二进制文件，要求“解码成 protobuf”或者“解码pb数据”
- 用户要求逆向 protobuf 数据、查看字段号 / wire type / 原始值

## 快速流程

按下面顺序执行：

1. 优先使用 `scripts/normalize_input.py` 把输入规范化成标准 hex / bytes
2. 再按 protobuf wire format 顺序解码字段
3. 对字段值做多种解释
4. 如有需要，再补 schema 映射或 XOR smart decode
5. 明确指出无法解析的剩余字节

## 1. 输入规范化

支持这些输入来源：

| 输入格式 | 识别方式 | 示例 |
|---|---|---|
| Java 十进制数组 | 数字、逗号、空格、负号 | `8, 150, 1` |
| Java 转义串 | 包含 `\` 转义，常见为八进制/十六进制/控制字符 | `\010\226\001` |
| Hex | 去空格和 `0x` 后全部是十六进制字符 | `08 96 01` |
| Base64 | 不满足 hex 时作为兜底 | `CJYB` |
| 二进制文件 | 直接读取原始 bytes | - |

使用与 ProtoDecodeX 一致的判断顺序：

1. Java 十进制数组
2. Java 转义串
3. Hex
4. Base64

规范化结果统一为 `Uint8Array` / `Buffer`。

优先执行脚本：

```bash
python3 scripts/normalize_input.py --input '8, 150, 1'
python3 scripts/normalize_input.py --input 'CJYB' --hex-only
```

使用规则：

1. 能执行脚本时，优先使用脚本，不要手写转换结果
2. 脚本输出的 `hex` 可作为后续 protobuf 解码的标准输入
3. 只有在脚本不可用时，才按文档规则手动转换

## 2. 字段解码规则

支持的 wire type：

| ID | 名称 | 读取方式 |
|---|---|---|
| `0` | `VARINT` | 读取一个 varint |
| `1` | `FIXED64` | 固定 8 字节 |
| `2` | `LENDELIM` | 先读长度 varint，再读 N 字节 |
| `5` | `FIXED32` | 固定 4 字节 |

解码时遵循这套逻辑：

1. 创建带 offset 的 reader
2. 先尝试跳过 gRPC 5 字节头
3. 如启用 `parseDelimited`，在消息边界先读取消息长度
4. 主循环中读取 tag varint
5. 计算：
   - `fieldNumber = tag >> 3`
   - `wireType = tag & 0x07`
6. 校验：
   - 字段号必须在 `1..536870911`
   - 不能落在保留段 `19000..19999`
   - wire type 只能是 `0/1/2/5`
7. 按 wire type 读取值
8. 任何一步失败时回滚到 checkpoint，并把剩余字节放入 `leftOver`

## 3. 值解释规则

### `VARINT`

至少给出这些解释：

- `uint`
- 可能的 `int8/int16/int32/int64` 二补数解释
- `sint` ZigZag 解释

### `FIXED32`

按小端解释为：

- `int32`
- `uint32`
- `float`

### `FIXED64`

按小端解释为：

- `int64`
- `uint64`
- `double`

### `LENDELIM`

按这个顺序处理：

1. 先尝试作为 UTF-8 / 可打印字符串
2. 不像字符串时按 bytes / pretty hex 展示
3. 可递归尝试当作嵌套 protobuf message 解码
4. 若符合 packed repeated 启发式，则标记为 packed repeated

## 4. 特殊处理

### gRPC 头

如果首字节是 `0x00` 且剩余字节不少于 5：

1. 读取 4 字节大端长度
2. 若长度不超过剩余字节数，则跳过这 5 字节
3. 否则回滚，按普通 protobuf 解析

### length-delimited 消息流

如果启用 `parseDelimited`：

- 先读取一段消息长度 varint
- 插入一个 `MSG_LEN_DELIMITER`
- 仅在该长度范围内继续解析当前消息

### packed repeated 启发式

只有在以下条件满足时才倾向标记为 packed repeated：

- 能完整拆成连续 varint
- 至少包含两个值
- 不是明显的可打印 ASCII 字符串
- 单字节 varint 占比足够高

## 5. 输出要求

输出结果至少包含：

```javascript
{
  parts: [
    {
      byteRange: [startOffset, endOffset],
      index: fieldNumber,
      type: wireType,
      value: rawValue
    }
  ],
  leftOver: Uint8Array
}
```

优先使用固定的树形文本格式输出，尤其适用于存在嵌套 message 的场景。推荐使用“单行树节点 + 原始值 + 候选解释”的紧凑形式：

```text
field 1 (LENDELIM) raw=0a 25 ... | embedded message
└── field 1 (LENDELIM) raw=08 01 10 01 ... | embedded message
    ├── field 1 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
    ├── field 2 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
    ├── field 3 (VARINT) raw=2 | uint=2 | sint=1
    └── field 4 (LENDELIM) raw=35 63 32 66 ... | string="123"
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

输出约束：

1. 每一行都以 `field <字段号>` 开头
2. 每行优先使用 `field N (TYPE) raw=... | 候选解释...` 的形式
3. `LENDELIM` 字段若可递归解码，先输出当前字段，再缩进输出子字段
4. 无 schema 时，不要只给单一语义，必须保留 `VARINT / FIXED32 / FIXED64 / LENDELIM` 原始类型，并补充候选解释
5. `VARINT` 默认显示 `uint`；若 `sint` 不同则同时显示 `sint`；值为 `0/1` 时补 `bool`
6. `FIXED32` 默认显示 `raw`、`int32`、`uint32`、`float`
7. `FIXED64` 默认显示 `raw`、`int64`、`uint64`、`double`
8. `LENDELIM` 默认显示 `raw`，并视情况补 `string`、`bytes`、`embedded message`、`packed repeated`
9. 可打印字符串使用双引号包裹
10. 原始 hex 很长时可截断显示为 `aa bb cc ...`
11. 若存在剩余未解码字节，在树形结果后单独补一行 `leftOver: <hex>`

说明结果时优先给出：

1. 字段号
2. wire type
3. 原始值
4. 人类可读解释
5. 是否存在嵌套消息 / packed repeated / 剩余未解码字节

## 6. 限制

- 这不是 `protoc`，不能替代完整 schema 驱动解析
- packed repeated 判断是启发式，不是强保证
- schema 解析只支持轻量 `.proto` 文本子集
- 若遇到非法字段号、非法 wire type 或截断数据，允许保留 `leftOver`

## 参考资料

- 官方语法与语言规范：[Proto3 Language Guide](https://protobuf.dev/programming-guides/proto3/)
- 官方编码格式文档：[Encoding](https://protobuf.dev/programming-guides/encoding/)
- 输入规范化脚本：`scripts/normalize_input.py`
- 细节规范与边界条件：见 [reference.md](reference.md)
- 具体输入输出样例：见 [examples.md](examples.md)
