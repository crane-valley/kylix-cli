# Kylix CLI

[![CI](https://github.com/crane-valley/kylix-cli/actions/workflows/ci.yml/badge.svg)](https://github.com/crane-valley/kylix-cli/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Command-line interface for post-quantum cryptography operations using the [Kylix](https://github.com/crane-valley/kylix) library.

## Security

> [!WARNING]
> This CLI uses the [Kylix](https://github.com/crane-valley/kylix) library, which is experimental and has **NOT been audited**. It is **NOT intended for production use**.

See [SECURITY.md](SECURITY.md) for this CLI's security policy and vulnerability reporting (issues in the cryptographic library go to [crane-valley/kylix](https://github.com/crane-valley/kylix/blob/main/SECURITY.md)).

## Installation

> [!WARNING]
> The pre-built installers and binaries currently ship v0.5.3, which predates the changes in the Unreleased section of [CHANGELOG.md](CHANGELOG.md), including the pure-signature change: v0.5.3 prints shared secrets to stdout and makes non-standard signatures. Until a new release is published, the current behavior requires building from source with the `cargo install --locked --git ...` command below (`kylix --version` on a source build of `main` still reports `0.5.3`).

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

Building the CLI with or without the `bench` feature requires Rust 1.85 or later.
Use current stable Rust for workspace tests and Criterion benchmarks.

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
kylix keygen -a ml-kem-768 -o kem

# ML-DSA (Digital Signature)
kylix keygen -a ml-dsa-65 -o dsa

# SLH-DSA (Stateless Hash-Based Signature)
kylix keygen -a slh-dsa-shake-128f -o slh
```

### Encapsulation/Decapsulation (ML-KEM)

```sh
# Encapsulate (writes ciphertext to file and shared secret to owner-only file)
kylix encaps --pub kem.pub -o ciphertext.ct --secret-file sender.secret

# Decapsulate (recovers shared secret to owner-only file)
kylix decaps --key kem.sec -i ciphertext.ct --secret-file receiver.secret

# Without --secret-file, these commands only work interactively (stderr a terminal, and for decaps also stdout) and otherwise refuse with exit code 1
kylix encaps --pub kem.pub -o ciphertext.ct
kylix decaps --key kem.sec -i ciphertext.ct

# Without -o, encaps writes only the ciphertext to stdout (and the secret to --secret-file)
kylix encaps --pub kem.pub --secret-file sender.secret
```

### Secret handling

- **Shared secrets never go to stdout**: `encaps` and `decaps` write the shared secret to `--secret-file <path>` if given, or otherwise print it to stderr as `Shared secret: <value>` (for `-f pem`, a `Shared secret:` line followed by the PEM block) only when stderr is a terminal (`decaps` additionally requires stdout to be a terminal). Otherwise the command refuses before reading any input or doing any work (exit code 1, nothing on stdout, no secret printed, any existing `-o` file left untouched). Scripts and CI must use `--secret-file`. `--secret-file` must not refer to the same file as `--pub` or `--output` (`encaps`), or `--key` or `--input` (`decaps`); `encaps` repeats the `--output` check before committing `--secret-file` to catch aliases of a newly created output path, and the check remains best effort because it compares paths rather than open file identities, so shell redirections of stdout or stdin to `--secret-file` are not detected.
- **Owner-only atomic secret files**: `.sec` files from `keygen` and `--secret-file` outputs are created via a temporary file accessible only to the current user (mode `0600` on Unix, depending on the file system honouring permissions; an explicit protected ACL granting access to the current user only on Windows) and renamed over the destination, with temporary files removed on failure (though they can remain if the process is killed). On Windows file systems without ACL support (FAT/exFAT, some network shares), `kylix` prints a warning and continues.
- **Key-pair replacement**: `keygen` writes both files to temporary files first, then renames `.sec` and then `.pub`, so a failure before the first rename leaves an existing pair untouched. Overwriting an existing `.pub` preserves its Unix permission bits, and output paths that are directories are rejected up front. The two renames are not atomic as a pair: if renaming `.pub` fails after `.sec` succeeds, a new `.sec` sits next to the old `.pub`.

### Sign/Verify (ML-DSA, SLH-DSA)

ML-DSA signing and verification read the message in 64 KiB chunks. Message
buffering stays bounded as the file grows. Verification checks the signature
structure before opening the message. The current SLH-DSA signing and
verification APIs take the whole message. In particular, signing needs the
same bytes for two separate hashes.

```sh
# Create a file to sign
echo "hello" > document.txt

# Sign and verify with ML-DSA
kylix sign --key dsa.sec -i document.txt -o document.sig
kylix verify --pub dsa.pub -i document.txt -s document.sig

# SLH-DSA requires --algo to distinguish -s/-f variants
kylix sign --key slh.sec --algo slh-dsa-shake-128f -i document.txt -o document.slh.sig
kylix verify --pub slh.pub --algo slh-dsa-shake-128f -i document.txt -s document.slh.sig
```

Signatures use the FIPS 204/205 pure signature interface with an empty context string, so signatures made with 0.5.3 and earlier must be re-created from the original files. Do not rely on an old signature that still verifies: one made over a file beginning with the bytes `00 00` verifies against the rest of that file, which is not the content that was signed.

For `sign` and `encaps`, use a separate output file. The CLI refuses to overwrite the signing key, input message, or encapsulation public key, including through hard links and symbolic links.

### Algorithm Information

```sh
kylix info
```

### Benchmarks (requires `bench` feature)

```sh
# Run all ML-KEM and ML-DSA benchmarks (SLH-DSA requires --algo)
kylix bench

# Benchmark specific algorithm
kylix bench -a ml-kem-768 -i 1000

# Compare with external tools (OpenSSL, liboqs)
kylix bench -a ml-kem-768 --compare

# Compare with OpenSSL
kylix bench -a ml-kem-768 --compare --with openssl
```

OpenSSL (3.5+) figures come from its own in-process `openssl speed` (which runs 1 second per operation regardless of `-i`), and liboqs figures come from its `speed_kem`/`speed_sig` tools. Each tool uses its own timing loop and inputs, so small differences are noise.

#### Comparing ML-KEM and ML-DSA with liboqs in CI

The **External Tools** jobs run five trials on each of Linux x86-64 and
Apple Silicon. Each trial compares both families on the same runner.

| Parameter sets | Operations | liboqs command per set |
|---|---|---|
| ML-KEM-512, ML-KEM-768, ML-KEM-1024 | keygen, encaps, decaps | `speed_kem -d 3` |
| ML-DSA-44, ML-DSA-65, ML-DSA-87 | keygen, sign, verify | `speed_sig -d 3` |

Kylix runs 30,000 iterations per operation per trial. Both ML-DSA tools
use 50-byte messages. Kylix varies the message for each deterministic
signature so a trial samples different signing costs. liboqs uses its own
signing loop with a fixed message.

Each table shows the median of five mean times per library and operation.
Each family has nine comparisons. Only strictly lower Kylix medians count
as wins. Expand the trial tables to check the spread.

The job summary and same-repository PR comment include the runner's CPU
model when available. Each comment links to the workflow attempt that
produced the report. Rerunning one platform posts only that platform's
new result. If posting fails, rerun the affected **External Tools** job.
Rerunning the comment job alone posts nothing.
Reports remain available for seven days as
`external-bench-<attempt>-<platform>` artifacts.

#### Comparing two CLI revisions in CI

Open the **Benchmarks** run on a PR and read the **Compare** job summaries
for Linux x86-64, Linux ARM64 and Apple Silicon. Each job compares the
GitHub test merge commit against its first parent, the exact base before
applying the PR. Both revisions build on the same runner with their own
lockfiles. Each job runs four pairs in alternating order, with 250 ms of
warm-up, one second of measurement and 20 samples per benchmark per run.

The change column is the median of `(candidate / base − 1) × 100` across
pairs. Negative means faster. Check the range and faster-pair count before
interpreting small differences. Added and removed benchmarks have no ratio.
If the benchmark code changed, check that like-named cases still measure
the same work. A median paired increase of at least 100% triggers a
warning and a comment on same-repository PRs. This is advisory.

To repeat a comparison, go to **Actions → Benchmarks → Run workflow** on
`main`. Enter two full lowercase commit SHAs from `kylix-cli` and choose a platform.
For example, to repeat the Apple Silicon comparison of ML-KEM-512 key
generation and ML-KEM-1024 encapsulation, choose `arm64-macos`, set the
filter to `^(ML-KEM-512/keygen|ML-KEM-1024/encaps)$`, select 12 pairs
and enable full Criterion defaults. Leave the filter empty for the full
suite. Full Criterion defaults across all cases and 12 pairs can take
more than an hour. Each `bench-output-<platform>` artifact contains `pairs.csv` with
the exact revisions, order and raw times in ns/iter for seven days.

The **Benchmark Track** workflow on `main` still publishes historical
results. Its measurements may come from different runners.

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

When `--format` is omitted, all inputs are auto-detected (PEM -> hex -> base64) and output defaults to hex. When `--format` is specified, it applies to all inputs and outputs, disabling auto-detection. PEM input must carry the label the operation expects (kind and algorithm family); hex and base64 are identified by length.

Use `--key-format` to read key files in a different format from other artifacts. This is useful when keys are stored in PEM but ciphertexts or signatures use hex or base64. `--key-format` overrides `--format` for key file decoding only.

```sh
# Explicit format (all inputs and outputs are base64; shared secret written to --secret-file)
kylix keygen -a ml-kem-768 -o kem64 -f base64
kylix encaps --pub kem64.pub -o ct.b64 -f base64 --secret-file sender64.secret

# No --format: auto-detect all inputs, hex output (shared secret written to --secret-file)
kylix decaps --key kem64.sec -i ct.b64 --secret-file receiver64.secret

# PEM keys with hex ciphertext (cross-format; shared secret written to --secret-file)
kylix keygen -a ml-kem-768 -o kempem -f pem
kylix encaps --pub kempem.pub -o ct.hex --key-format pem -f hex --secret-file senderpem.secret
kylix decaps --key kempem.sec -i ct.hex --key-format pem -f hex --secret-file receiverpem.secret
```

## License

MIT License - see [LICENSE](LICENSE) for details.
