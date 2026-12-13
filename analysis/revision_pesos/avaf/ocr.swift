import Foundation
import PDFKit
import Vision
import AppKit
let a = CommandLine.arguments
guard let doc = PDFDocument(url: URL(fileURLWithPath: a[1])) else { exit(1) }
var out = ""
for i in 0..<doc.pageCount {
  guard let p = doc.page(at: i) else { continue }
  let b = p.bounds(for: .mediaBox); let sc: CGFloat = 2.5
  let w = Int(b.width*sc), h = Int(b.height*sc)
  let cs = CGColorSpaceCreateDeviceGray()
  guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0, space: cs, bitmapInfo: CGImageAlphaInfo.none.rawValue) else { continue }
  ctx.setFillColor(gray: 1, alpha: 1); ctx.fill(CGRect(x:0,y:0,width:w,height:h))
  ctx.scaleBy(x: sc, y: sc); p.draw(with: .mediaBox, to: ctx)
  guard let img = ctx.makeImage() else { continue }
  let req = VNRecognizeTextRequest(); req.recognitionLevel = .accurate; req.recognitionLanguages = ["es-ES","ca-ES"]
  try? VNImageRequestHandler(cgImage: img).perform([req])
  out += "\n=====PAG \(i+1)=====\n"
  for o in req.results ?? [] { if let t = o.topCandidates(1).first { out += t.string + "\n" } }
}
try? out.write(toFile: a[2], atomically: true, encoding: .utf8)
