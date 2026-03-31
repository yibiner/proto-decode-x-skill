# Protobuf Decode Reference

本文件提供 `SKILL.md` 的补充细节，用于在需要时快速确认 protobuf wire format、边界条件和 ProtoDecodeX 的具体判定规则。

## 官方资料

- 官方语法与语言规范：[Proto3 Language Guide](https://protobuf.dev/programming-guides/proto3/)
- 官方编码格式文档：[Encoding](https://protobuf.dev/programming-guides/encoding/)

## 1. Tag 结构

protobuf 每个字段都以前置 tag 开头：

```text
tag = (field_number << 3) | wire_type
```

拆解规则：

- `field_number = tag >> 3`
- `wire_type = tag & 0x07`

## 2. Varint 规则

varint 采用 7 bit 数据位 + 1 bit 延续位：

```text
1xxxxxxx 1xxxxxxx 0xxxxxxx
```

含义：

- 最高位为 `1`：后面还有字节
- 最高位为 `0`：当前字节是最后一个字节

示例：`300` 编码为 `AC 02`

```text
AC = 10101100 -> 数据位 0101100
02 = 00000010 -> 数据位 0000010
拼接后得到 300
```

ProtoDecodeX 使用 `JSBI` 处理 varint，原因是 protobuf 的整数可能超过 JavaScript 安全整数范围。

## 3. 支持的 wire type

| wire type | 名称 | 常见含义 | 读取方式 |
|---|---|---|---|
| `0` | `VARINT` | `int32/int64/uint32/uint64/sint32/sint64/bool/enum` | 读取一个 varint |
| `1` | `FIXED64` | `fixed64/sfixed64/double` | 固定 8 字节 |
| `2` | `LENDELIM` | `string/bytes/embedded message/packed repeated` | 长度 varint + N 字节 |
| `5` | `FIXED32` | `fixed32/sfixed32/float` | 固定 4 字节 |

不支持：

- `3` / `4` group 类型

若遇到不支持的 wire type，按无效字段处理并停止继续解析。

## 4. 各类型值解释

### `VARINT`

同一个原始值会尝试给出多种解释：

- `uint`
- `int8`
- `int16`
- `int32`
- `int64`
- `sint`（ZigZag）

ZigZag 规则：

- 偶数：`n / 2`
- 奇数：`-(n + 1) / 2`

常见映射：

| 原始 varint | ZigZag 结果 |
|---|---|
| `0` | `0` |
| `1` | `-1` |
| `2` | `1` |
| `3` | `-2` |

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

按以下顺序判断：

1. 先读取长度 varint
2. 再读取指定字节数
3. 尝试当作可打印字符串
4. 不像字符串时按 bytes / hex 展示
5. 视情况递归尝试为嵌套 protobuf
6. 视情况标记为 packed repeated

## 5. gRPC 头判定

ProtoDecodeX 会先尝试识别 gRPC 头：

```text
[compression_flag: 1 byte] [message_length: 4 bytes, big-endian]
```

判定条件：

1. 首字节是 `0x00`
2. 剩余字节数不少于 5
3. 读取到的 4 字节大端长度不超过剩余字节数

满足时跳过这 5 字节；否则回滚，按普通 protobuf 解析。

## 6. Delimited 消息流

当启用 `parseDelimited` 时，输入会被视为：

```text
[msg_len][msg_bytes][msg_len][msg_bytes]...
```

行为：

- 每次先读取消息长度 varint
- 插入一个 `MSG_LEN_DELIMITER`
- 仅在当前消息范围内继续解析字段

## 7. Packed Repeated 启发式

ProtoDecodeX 并不依赖 schema 强判断 packed repeated，而是用启发式：

需要同时满足：

- 全部字节都能完整拆为连续 varint
- 至少有两个值
- 不像纯可打印 ASCII 字符串
- 单字节 varint 占比较高

限制：

- 没有 schema 时，字符串和 packed repeated 并不能 100% 准确区分

## 8. 非法数据处理

以下情况会停止继续解析：

- 字段号小于 `1`
- 字段号大于 `536870911`
- 字段号落在 `19000..19999`
- wire type 不在 `0/1/2/5`
- 数据被截断，无法完成当前字段读取

停止时的处理方式：

1. 回滚到当前字段开始前的 checkpoint
2. 之前成功解析的字段保留
3. 其余未消费字节进入 `leftOver`

## 9. 轻量 schema 解析范围

`ProtobufSchemaParser` 只支持轻量 `.proto` 子集。

支持：

- `message Name { ... }`
- 普通字段：`type name = number;`
- `optional`
- `repeated`
- `//` 单行注释

忽略：

- `syntax`
- `package`
- `import`
- `option`
- `enum`
- `oneof`
- `map`
- 嵌套 message
- `reserved`
- `extensions`

校验规则：

- 至少要有一个 `message`
- 同一 message 内 field number 不能重复

## 10. XOR Smart Decode

用于单字节 XOR 混淆场景：

```javascript
result[i] = bytes[i] ^ key
```

常规流程：

1. 尝试 `0x00..0xFF`
2. 对每个 key 执行整段 XOR
3. 把结果重新送入 protobuf 解码
4. 产出能形成有效字段结构的候选项

## 11. 辅助函数与实现约束

常见辅助函数：

| 函数 | 作用 |
|---|---|
| `detectInputFormat(input)` | 判断输入更像哪种来源格式 |
| `bufferToPrettyHex(buf)` | 把 bytes 转成带空格的 hex |
| `bufferLeToBeHex(buf)` | little-endian bytes 转 big-endian hex |
| `isHex(string)` | 判断是否全为十六进制字符 |

实现约束：

- `parseInput` 和 `decodeProto` 都带缓存
- 缓存只是性能优化，不影响语义
- 最终以 `parts + leftOver` 作为结果边界
