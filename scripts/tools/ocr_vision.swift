import AppKit
import Foundation
import Vision

// 用法：ocr <图片...>；按顺序输出每页识别文本，用分页标记分隔。
let paths = Array(CommandLine.arguments.dropFirst())
for path in paths {
    guard let image = NSImage(contentsOfFile: path),
          let cg = image.cgImage(forProposedRect: nil, context: nil, hints: nil) else {
        FileHandle.standardError.write("无法读取 \(path)\n".data(using: .utf8)!)
        continue
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["zh-Hans", "en-US"]
    request.usesLanguageCorrection = true
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    do {
        try handler.perform([request])
    } catch {
        FileHandle.standardError.write("识别失败 \(path): \(error)\n".data(using: .utf8)!)
        continue
    }
    let texts = (request.results ?? []).compactMap { $0.topCandidates(1).first?.string }
    print("===== \(URL(fileURLWithPath: path).lastPathComponent) =====")
    print(texts.joined(separator: "\n"))
}
