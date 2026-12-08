"""Offline command and trusted inventory for the sealed Java inventory pilot."""

from __future__ import annotations

from hashlib import sha256

ROOT = "experiments/original-ai-code/java-inventory-v0"
POM = f"{ROOT}/pom.xml"
SOURCE = f"{ROOT}/src/main/java/org/genesis/pilot/Inventory.java"
UPLOADED_POM = "pom.xml"
UPLOADED_SOURCE = SOURCE.removeprefix(ROOT + "/")
TEST_ROOT = "tests/fixtures/java-inventory-v0/src/test/java/org/genesis/pilot"
FIXED_TEST = f"{TEST_ROOT}/InventoryTest.java"
CHARACTERIZATION_TEST = f"{TEST_ROOT}/InventoryCharacterizationTest.java"
POM_SHA256 = "147177034a70f1d2a8cb528a0a8252ef0b060b18c77db0c0297a601481d9225b"
SOURCE_SHA256 = "64578428482fd874797fb56822b50690f30565afbc5c1a4bed2b27128a4d2e21"
FIXED_TEST_SHA256 = "657ad49bbf768864036f15570cd721baa1f54dc4697fa54a0cf22719018165ca"
SUREFIRE_VERSION = "3.5.3"
JACOCO_VERSION = "0.8.13"
MAVEN_VERSION = "3.9.11"


def command(operation: str) -> tuple[str, ...]:
    maven = (
        "/usr/local/bin/mvn", "-B", "-ntp", "-o", "-Dmaven.repo.local=/opt/genesis/maven",
        "-f", POM,
    )
    if operation == "build":
        return (*maven, "-Dmaven.test.skip=true", "compile")
    jacoco = f"org.jacoco:jacoco-maven-plugin:{JACOCO_VERSION}"
    return (*maven, f"{jacoco}:prepare-agent", "test", f"{jacoco}:report")


def verified_inputs(
    files: dict[str, bytes], operation: str, characterization: bytes | None,
) -> tuple[dict[str, bytes], dict[str, str]]:
    """Keep the pilot configuration exact and add tests only to the derivative."""
    if set(files) != {POM, SOURCE, FIXED_TEST}:
        raise ValueError("Unexpected pilot inventory.")
    hashes = {path: sha256(data).hexdigest() for path, data in files.items()}
    if hashes[POM] != POM_SHA256 or hashes[FIXED_TEST] != FIXED_TEST_SHA256:
        raise ValueError("Pilot configuration or tests differ from V0.")
    if operation == "characterize" and hashes[SOURCE] != SOURCE_SHA256:
        raise ValueError("Characterization requires the sealed V0 source.")
    if characterization is not None:
        if operation == "build" or not 0 < len(characterization) <= 16 * 1024:
            raise ValueError("Unexpected characterization input.")
        files = {**files, CHARACTERIZATION_TEST: characterization}
        hashes[CHARACTERIZATION_TEST] = sha256(characterization).hexdigest()
    return files, hashes
