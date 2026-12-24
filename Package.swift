// swift-tools-version: 6.0
import PackageDescription

let package = Package(
    name: "OtpXtract",
    platforms: [
        .iOS(.v15),
        .macOS(.v13),
        .watchOS(.v8),
        .tvOS(.v15),
        .visionOS(.v1),
    ],
    products: [
        .library(
            name: "OtpXtract",
            targets: ["OtpXtract"]
        ),
        .executable(
            name: "otpxtract-cli",
            targets: ["OtpXtractCLI"]
        ),
    ],
    targets: [
        .target(
            name: "OtpXtract",
            path: "runtimes/swift/Sources/OtpXtract"
        ),
        .executableTarget(
            name: "OtpXtractCLI",
            dependencies: ["OtpXtract"],
            path: "runtimes/swift/Sources/OtpXtractCLI"
        ),
        .testTarget(
            name: "OtpXtractTests",
            dependencies: ["OtpXtract"],
            path: "runtimes/swift/Tests/OtpXtractTests"
        ),
    ]
)
