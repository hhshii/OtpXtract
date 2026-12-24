plugins {
    kotlin("jvm") version "2.1.0"
    `maven-publish`
}

group = "dev.otpxtract"
version = "1.0.0"

repositories {
    mavenCentral()
}

kotlin {
    jvmToolchain(17)
}

dependencies {
    testImplementation(kotlin("test"))
}

tasks.test {
    useJUnitPlatform()
}

publishing {
    publications {
        create<MavenPublication>("maven") {
            from(components["java"])
            artifactId = "otpxtract"
        }
    }
}
