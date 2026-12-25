import CoreGraphics
import Foundation
let pid = Int(CommandLine.arguments[1])!
let list = CGWindowListCopyWindowInfo([.optionAll], kCGNullWindowID) as! [[String: Any]]
for w in list {
    if (w[kCGWindowOwnerPID as String] as? Int) == pid {
        let b = w[kCGWindowBounds as String] as! [String: Any]
        print(w[kCGWindowNumber as String]!, w[kCGWindowLayer as String]!, w[kCGWindowIsOnscreen as String] ?? 0, b["Width"]!, b["Height"]!, w[kCGWindowName as String] ?? "")
    }
}
