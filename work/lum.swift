// 이미지 내용 대신 비식별 수치만 출력한다: 평균 밝기(0-255)와 밝기 16 초과 픽셀 비율(%). 검은 화면 판정용.
import Foundation
import CoreGraphics
import ImageIO
guard CommandLine.arguments.count == 2,
      let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: CommandLine.arguments[1]) as CFURL, nil),
      let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { fputs("usage: lum PNG\n", stderr); exit(2) }
let w = 160, h = 100   // 축소본으로 충분하다
var px = [UInt8](repeating: 0, count: w * h * 4)
let ctx = CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                    space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
var sum = 0.0, lit = 0
for i in stride(from: 0, to: px.count, by: 4) {
    let y = 0.2126 * Double(px[i]) + 0.7152 * Double(px[i + 1]) + 0.0722 * Double(px[i + 2])
    sum += y; if y > 16 { lit += 1 }
}
print(String(format: "lum %.1f lit %.1f%%", sum / Double(w * h), 100 * Double(lit) / Double(w * h)))
