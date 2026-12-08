// 用 macOS 自带的 Vision 框架在本机检测人脸：faces a.jpg b.jpg … → 每行 "文件名\tx,y,w,h;…"（归一化，原点在左上）
// 小脸容易漏：整图检测一遍，再把图切成 3×3 有重叠的小块逐块检测，结果合并去重。
import Foundation
import Vision
import AppKit

func detect(_ cg: CGImage) -> [CGRect] {
    let req = VNDetectFaceRectanglesRequest()
    try? VNImageRequestHandler(cgImage: cg).perform([req])
    return (req.results ?? []).map { $0.boundingBox }
}

func iou(_ a: CGRect, _ b: CGRect) -> CGFloat {
    let i = a.intersection(b); if i.isNull { return 0 }
    let inter = i.width * i.height
    return inter / (a.width * a.height + b.width * b.height - inter)
}

for path in CommandLine.arguments.dropFirst() {
    guard let img = NSImage(contentsOfFile: path),
          let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) else { print("\(path)\tERR"); continue }
    let W = CGFloat(cg.width), H = CGFloat(cg.height)
    // Vision 的坐标：归一化、原点在左下；统一换成整图上的左上原点
    var found = detect(cg).map { CGRect(x: $0.minX, y: 1 - $0.maxY, width: $0.width, height: $0.height) }
    let n = Int(ProcessInfo.processInfo.environment["TILES"] ?? "4") ?? 4, ov: CGFloat = 0.3
    let tw = W / CGFloat(n), th = H / CGFloat(n)
    for i in 0..<n { for j in 0..<n {
        let x0 = max(0, CGFloat(i) * tw - tw * ov), y0 = max(0, CGFloat(j) * th - th * ov)
        let r = CGRect(x: x0, y: y0, width: min(W - x0, tw * (1 + 2 * ov)), height: min(H - y0, th * (1 + 2 * ov)))
        guard let tile = cg.cropping(to: r) else { continue }
        for b in detect(tile) {
            let g = CGRect(x: (r.minX + b.minX * r.width) / W, y: (r.minY + (1 - b.maxY) * r.height) / H,
                           width: b.width * r.width / W, height: b.height * r.height / H)
            if !found.contains(where: { iou($0, g) > 0.3 }) { found.append(g) }
        }
    }}
    print("\(path)\t" + found.map { String(format: "%.4f,%.4f,%.4f,%.4f", $0.minX, $0.minY, $0.width, $0.height) }.joined(separator: ";"))
}
