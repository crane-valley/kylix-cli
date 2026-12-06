# Kylix CLI

[![CI](https://github.com/crane-valley/kylix-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/crane-valley/kylix-cli/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Command-line interface for post-quantum cryptography operations using the [Kylix](https://github.com/crane-valley/kylix) library.

## Security

> [!WARNING]
> This CLI uses the [Kylix](https://github.com/crane-valley/kylix) library, which is experimental and has **NOT been audited**. It is **NOT intended for production use**.

See [SECURITY.md](https://github.com/crane-valley/kylix/blob/main/SECURITY.md) for security policy and vulnerability reporting.

## Installation

### Pre-built Binaries

**Linux/macOS:**

```sh
curl --proto '=https' --tlsv1.2 -LsSf https://github.com/crane-valley/kylix-cli/releases/latest/download/kylix-cli-installer.sh | sh
```

**Windows (PowerShell):**

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://github.com/crane-valley/kylix-cli/releases/latest/download/kylix-cli-installer.ps1 | iex"
```

### Verifying a release

Releases published after v0.5.3 can be verified using GitHub build provenance attestations, which cover the release archives and the installer scripts. Releases v0.5.3 and earlier have no attestations.

```sh
gh attestation verify <downloaded-file> --repo crane-valley/kylix-cli

# Optionally verify the signer workflow:
gh attestation verify <downloaded-file> --repo crane-valley/kylix-cli \
  --signer-workflow crane-valley/kylix-cli/.github/workflows/release.yml
```

To verify an installer, download it, verify it, and then run it instead of piping it into a shell:

```sh
curl --proto '=https' --tlsv1.2 -LsSf -o kylix-cli-installer.sh \
  https://github.com/crane-valley/kylix-cli/releases/latest/download/kylix-cli-installer.sh
gh attestation verify kylix-cli-installer.sh --repo crane-valley/kylix-cli \
  && sh kylix-cli-installer.sh
```

### From Source

```sh
cargo install --locked --git https://github.com/crane-valley/kylix-cli kylix-cli
```

With benchmark feature:

```sh
cargo install --locked --git https://github.com/crane-valley/kylix-cli kylix-cli --features bench
```

> [!NOTE]
> `kylix-cli` is not published on crates.io; a `kylix-cli` crate there does not come from this project. Release tags v0.5.0 through v0.5.3 of `kylix-cli` depended on `kylix-pqc` from crates.io, which has since been removed, so those tags no longer build from source.

## Usage

### Key Generation

```sh
# ML-KEM (Key Encapsulation)
kylix keygen -a ml-kem-768 -o mykey

# ML-DSA (Digital Signature)
kylix keygen -a ml-dsa-65 -o mykey

# SLH-DSA (Stateless Hash-Based Signature)
kylix keygen -a slh-dsa-shake-128f -o mykey
```

### Encapsulation/Decapsulation (ML-KEM)

```sh
# Encapsulate (creates shared secret and ciphertext)
kylix encaps --pub mykey.pub -o ciphertext.ct

# Decapsulate (recovers shared secret from ciphertext)
kylix decaps --key mykey.sec -i ciphertext.ct

# Write shared secret to file instead of console
kylix encaps --pub mykey.pub -o ciphertext.ct --secret-file shared.secret
kylix decaps --key mykey.sec -i ciphertext.ct --secret-file shared.secret
```

### Sign/Verify (ML-DSA, SLH-DSA)

```sh
# Sign a file
kylix sign --key mykey.sec -i document.txt -o document.sig

# Verify a signature
kylix verify --pub mykey.pub -i document.txt -s document.sig
```

Signatures use the FIPS 204/205 pure signature interface with an empty context string, so signatures made with 0.5.3 and earlier must be re-created from the original files. Do not rely on an old signature that still verifies: one made over a file beginning with the bytes `00 00` verifies against the rest of that file, which is not the content that was signed.

### Algorithm Information

```sh
kylix info
```

### Benchmarks (requires `bench` feature)

```sh
# Run benchmarks for all algorithms
kylix bench

# Benchmark specific algorithm
kylix bench -a ml-kem-768 -i 1000

# Compare with external tools (OpenSSL, liboqs)
kylix bench -a ml-kem-768 --compare

# Compare with OpenSSL
kylix bench -a ml-kem-768 --compare --with openssl
```

OpenSSL (3.5+) figures come from its own in-process `openssl speed` (which runs 1 second per operation regardless of `-i`), and liboqs figures come from its `speed_kem`/`speed_sig` tools. Each tool uses its own timing loop and inputs, so small differences are noise.

### Shell Completions

```sh
# Bash
mkdir -p ~/.local/share/bash-completion/completions
kylix completions bash > ~/.local/share/bash-completion/completions/kylix

# Zsh (add ~/.zfunc to fpath in .zshrc)
mkdir -p ~/.zfunc
kylix completions zsh > ~/.zfunc/_kylix

# Fish
mkdir -p ~/.config/fish/completions
kylix completions fish > ~/.config/fish/completions/kylix.fish
```

```powershell
# PowerShell (add to $PROFILE)
kylix completions powershell >> $PROFILE
```

## Supported Algorithms

| Algorithm | Type | NIST Level | Standard |
|-----------|------|------------|----------|
| ML-KEM-512 | KEM | 1 | FIPS 203 |
| ML-KEM-768 | KEM | 3 | FIPS 203 |
| ML-KEM-1024 | KEM | 5 | FIPS 203 |
| ML-DSA-44 | Signature | 2 | FIPS 204 |
| ML-DSA-65 | Signature | 3 | FIPS 204 |
| ML-DSA-87 | Signature | 5 | FIPS 204 |
| SLH-DSA-SHAKE-128s/f | Signature | 1 | FIPS 205 |
| SLH-DSA-SHAKE-192s/f | Signature | 3 | FIPS 205 |
| SLH-DSA-SHAKE-256s/f | Signature | 5 | FIPS 205 |

## Encoding Formats

- `hex` - Hexadecimal encoding (default output)
- `base64` - Base64 encoding
- `pem` - PEM format with algorithm-specific headers

When `--format` is omitted, all inputs are auto-detected (PEM → hex → base64) and output defaults to hex. When `--format` is specified, it applies to all inputs and outputs, disabling auto-detection.

Use `--key-format` to read key files in a different format from other artifacts. This is useful when keys are stored in PEM but ciphertexts or signatures use hex or base64. `--key-format` overrides `--format` for key file decoding only.

```sh
# Explicit format (all inputs must be base64, output is base64)
kylix encaps --pub mykey.pub -o ciphertext.ct -f base64

# No --format: auto-detect all inputs, hex output
kylix decaps --key mykey.sec -i ciphertext.ct

# PEM keys with hex ciphertext (cross-format)
kylix encaps --pub mykey.pub -o ct.hex --key-format pem -f hex
kylix decaps --key mykey.sec -i ct.hex --key-format pem -f hex
```

## License

MIT License - see [LICENSE](LICENSE) for details.
