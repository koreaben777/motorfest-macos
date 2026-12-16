import Foundation
import Vision
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.recognitionLanguages = ["en-US", "ko-KR"]
try VNImageRequestHandler(url: URL(fileURLWithPath: CommandLine.arguments[1])).perform([req])
for r in req.results ?? [] {
 if let t = r.topCandidates(1).first?.string {
  let b = r.boundingBox
  print(String(format:"%.2f %.2f ", b.midX, 1-b.midY) + t)
 }
}
