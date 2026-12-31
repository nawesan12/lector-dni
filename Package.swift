// swift-tools-version:5.10
// Cliente Swift del lector de DNI argentino (iOS, macOS, Linux). El código está en clientes/swift;
// este archivo va en la raíz porque Swift Package Manager sólo busca ahí.
import PackageDescription

let package = Package(
    name: "LectorDNI",
    platforms: [.iOS(.v15), .macOS(.v12), .tvOS(.v15), .watchOS(.v8)],
    products: [.library(name: "LectorDNI", targets: ["LectorDNI"])],
    targets: [
        .target(name: "LectorDNI", path: "clientes/swift/Sources/LectorDNI"),
        .testTarget(name: "LectorDNITests", dependencies: ["LectorDNI"], path: "clientes/swift/Tests/LectorDNITests"),
    ]
)
