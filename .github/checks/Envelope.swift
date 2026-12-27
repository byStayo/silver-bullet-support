import CryptoKit
import Foundation

// Only the isolated envelope steps have the temporary QA key.
do {
  guard CommandLine.arguments.count == 4,
        let text = ProcessInfo.processInfo.environment["CHECK_KEY"],
        let bytes = Data(base64Encoded: text), bytes.count == 32 else { exit(1) }
  let mode = CommandLine.arguments[1]
  let input = URL(fileURLWithPath: CommandLine.arguments[2])
  let output = URL(fileURLWithPath: CommandLine.arguments[3])
  let key = SymmetricKey(data: bytes)
  let data = try Data(contentsOf: input)
  let result: Data
  switch mode {
  case "open":
    result = try AES.GCM.open(AES.GCM.SealedBox(combined: data), using: key)
  case "seal":
    guard data.count <= 4 * 1024 * 1024,
          try JSONSerialization.jsonObject(with: data) is [String: Any],
          let sealed = try AES.GCM.seal(data, using: key).combined else { exit(2) }
    result = sealed
  default: exit(1)
  }
  try result.write(to: output, options: .withoutOverwriting)
} catch { exit(1) }
