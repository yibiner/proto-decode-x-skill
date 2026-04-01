# Protobuf Decode Examples

本文件保留最常见的输入与输出样例，写法与 `SKILL.md` 保持一致：强调“输入 -> 判断 -> 结果”。

## 1. 最简单的 varint 字段

输入：

```text
08 96 01
```

判断：

1. `08` 是 tag
2. `fieldNumber = 1`
3. `wireType = 0`，即 `VARINT`
4. `96 01` 解出值 `150`

结果：

```javascript
{
  parts: [
    {
      byteRange: [0, 3],
      index: 1,
      type: 0,
      value: "150"
    }
  ],
  leftOver: Uint8Array(0)
}
```

常见解释：

- `uint = 150`
- `int8 = -106`
- `sint = 75`

## 2. 多字段混合类型

输入：

```text
08 01 15 00 00 48 42 1a 05 68 65 6c 6c 6f
```

结果可读为：

| 字段号 | wire type | 原始值 | 常见解释 |
|---|---|---|---|
| `1` | `VARINT` | `1` | 可视为 `uint=1` / `bool=true` |
| `2` | `FIXED32` | `00 00 48 42` | `float=50.0` |
| `3` | `LENDELIM` | `68 65 6c 6c 6f` | `"hello"` |

对应结果：

```javascript
{
  parts: [
    { byteRange: [0, 2], index: 1, type: 0, value: "1" },
    { byteRange: [2, 7], index: 2, type: 5, value: Uint8Array([0x00, 0x00, 0x48, 0x42]) },
    { byteRange: [7, 14], index: 3, type: 2, value: Uint8Array([0x68, 0x65, 0x6c, 0x6c, 0x6f]) }
  ],
  leftOver: Uint8Array(0)
}
```

## 3. 嵌套 message

输入：

```text
0a 03 08 96 01
```

第一层结果：

| 字段号 | wire type | 原始值 |
|---|---|---|
| `1` | `LENDELIM` | `08 96 01` |

若把 `08 96 01` 继续递归解码，可得到：

| 字段号 | wire type | 值 |
|---|---|---|
| `1` | `VARINT` | `150` |

## 4. 输入格式识别

这些输入最终都会归一到同一组 bytes：

### Hex

```text
08 96 01
```

判定为 `hex`。

### 带 `0x` 前缀的 Hex

```text
0x08 0x96 0x01
```

去掉 `0x` 和空格后仍然是 hex。

### Base64

```text
CJYB
```

不满足 hex 时，按 `base64` 处理，最终也是 `08 96 01`。

### Java 十进制数组

```text
8, 150, 1
```

判定为 `java-decimal-array`。

### 带负数的 Java 十进制数组

```text
8, -106, 1
```

`-106` 会转为 `150`，最终还是 `08 96 01`。

### Java 转义串

```text
\010\226\001
```

判定为 `java-escape-string`，八进制值分别对应 `8 / 150 / 1`。

## 5. gRPC 头

输入：

```text
00 00 00 00 03 08 96 01
```

判断：

1. 首字节是 `0x00`
2. 后面 4 字节大端长度是 `3`
3. 剩余字节数足够
4. 因此先跳过 gRPC 头，再解码 `08 96 01`

结果：

- 字段 `1`
- `VARINT`
- 值 `150`

## 6. Delimited 消息流

输入：

```text
03 08 96 01 02 08 01
```

当 `parseDelimited = true` 时，可读为：

| 部分 | 类型 | 值 |
|---|---|---|
| `MSG_LEN_DELIMITER` | `-1` | `3` |
| 字段 `1` | `VARINT` | `150` |
| `MSG_LEN_DELIMITER` | `-1` | `2` |
| 字段 `1` | `VARINT` | `1` |

## 7. ZigZag 解释

`sint` 的常见映射：

| 原始 varint | `uint` | `sint` |
|---|---|---|
| `0` | `0` | `0` |
| `1` | `1` | `-1` |
| `2` | `2` | `1` |
| `3` | `3` | `-2` |
| `4` | `4` | `2` |

## 8. FIXED64 解释

输入 bytes：

```text
00 00 00 00 00 00 59 40
```

常见解释：

| 类型 | 值 |
|---|---|
| `double` | `100.0` |
| `uint64` | `4636737291354636288` |
| `int64` | `4636737291354636288` |

## 9. schema 增强显示

schema：

```proto
message Person {
  string name = 1;
  int32 age = 2;
  repeated string tags = 3;
}
```

输入：

```text
0a 05 41 6c 69 63 65 10 1e 1a 03 64 65 76
```

无 schema 时：

| 字段号 | 类型 | 值 |
|---|---|---|
| `1` | `LENDELIM` | `"Alice"` |
| `2` | `VARINT` | `30` |
| `3` | `LENDELIM` | `"dev"` |

有 schema 时：

| 字段号 | 字段名 | 类型 | 值 |
|---|---|---|---|
| `1` | `name` | `string` | `"Alice"` |
| `2` | `age` | `int32` | `30` |
| `3` | `tags` | `repeated string` | `"dev"` |

## 10. XOR Smart Decode

原始 protobuf：

```text
08 96 01
```

若被 `0x42` XOR 后得到：

```text
4a d4 43
```

处理思路：

1. 从 `0x00` 开始尝试
2. 对每个 key 执行整段 XOR
3. 把结果送回 protobuf 解码
4. 当 key 为 `0x42` 时恢复出 `08 96 01`
5. 因而得到有效结果：字段 `1`，值 `150`

## 11. 残留未解码字节

输入：

```text
08 96 01 FF FF
```

结果：

```javascript
{
  parts: [
    {
      byteRange: [0, 3],
      index: 1,
      type: 0,
      value: "150"
    }
  ],
  leftOver: Uint8Array([0xFF, 0xFF])
}
```

含义：

- 前 3 字节能正常解码
- 后续字节不足以完成下一个字段读取
- 因此剩余字节保留在 `leftOver`

## 12. 固定树形输出格式

当存在嵌套 message 时，优先输出为“单行树节点 + 原始值 + 候选解释”的紧凑格式：

```text
field 1 (LENDELIM) raw=0a 25 ... | embedded message
└── field 1 (LENDELIM) raw=08 01 10 01 18 02 22 1d ... | embedded message
    ├── field 1 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
    ├── field 2 (VARINT) raw=1 | uint=1 | sint=-1 | bool=true
    ├── field 3 (VARINT) raw=2 | uint=2 | sint=1
    └── field 4 (LENDELIM) raw=35 63 32 66 61 66 ... | string="5c2faf3cf491-0131Q60X35E8G4EU"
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

适用规则：

- 父节点先输出字段号、wire type、原始值
- 再在同一行补候选解释，用 `|` 分隔
- 能继续解码的 `LENDELIM` 再向下展开
- `VARINT` 默认显示 `uint`，有意义时补 `sint`、`bool`
- `FIXED32 / FIXED64` 显示原始 hex 与多种数值解释
- 字符串使用双引号
- 若有剩余字节，最后补 `leftOver: ...`

这种形式比只输出 `field N = value` 更方便，因为它同时保留了：

- 结构层级
- 原始编码事实
- 多种候选语义解释
