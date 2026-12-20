use anyhow::{Context, Result};
use kylix_pqc::ml_kem::{self, Kem};
use std::fs::File;
use std::io::{self, IsTerminal, Write};
use std::path::PathBuf;
use zeroize::Zeroizing;

use crate::cli::{Algorithm, OutputFormat};
use crate::io::{
    decode_input, encode_output, ensure_distinct_from_secret_file, shared_secret_sink,
    write_secret_to_stderr, ArtifactOutput, InputFormat, KemCommand, ReservedSecretFile,
};

const PUBLIC_KEY_LABELS: [&str; 1] = [Algorithm::MlKem768.info().pub_label];

/// Encapsulate a shared secret
pub(crate) fn cmd_encaps(
    pubkey: &PathBuf,
    output: Option<&PathBuf>,
    secret_file: Option<&PathBuf>,
    key_format: Option<OutputFormat>,
    format: Option<OutputFormat>,
    verbose: bool,
) -> Result<()> {
    shared_secret_sink(
        KemCommand::Encaps,
        secret_file.is_some(),
        io::stderr().is_terminal(),
        io::stdout().is_terminal(),
    )?;
    if let Some(sf_path) = secret_file {
        ensure_distinct_from_secret_file(sf_path, "--pub", pubkey)?;
        if let Some(out_path) = output {
            ensure_distinct_from_secret_file(sf_path, "--output", out_path)?;
        }
    }

    let public_key = File::open(pubkey).context("Failed to read public key file")?;
    let pk_data = io::read_to_string(&public_key).context("Failed to read public key file")?;
    let key = decode_input(
        &pk_data,
        "public key",
        InputFormat::key(key_format, format),
        &PUBLIC_KEY_LABELS,
    )?;
    let pk_bytes = key.bytes;

    let out_format = format.unwrap_or_default();

    let algo = Algorithm::detect_kem_from_pub_key(pk_bytes.len())
        .map_err(|err| key.hex_hint.explain(err))?;

    if verbose {
        eprintln!("Detected algorithm: {}", algo);
        eprintln!("Public key size: {} bytes", pk_bytes.len());
    }

    let ciphertext = output
        .map(|path| ArtifactOutput::new(path, [("--pub", public_key)]))
        .transpose()?;
    let reserved_secret = secret_file
        .map(|sf_path| ReservedSecretFile::create(sf_path))
        .transpose()?;

    let (ct_bytes, ss_bytes_raw): (Vec<u8>, Vec<u8>) = match algo {
        Algorithm::MlKem512 => kem_encaps!(ml_kem::ml_kem_512, ml_kem::MlKem512, pk_bytes),
        Algorithm::MlKem768 => kem_encaps!(ml_kem::ml_kem_768, ml_kem::MlKem768, pk_bytes),
        Algorithm::MlKem1024 => kem_encaps!(ml_kem::ml_kem_1024, ml_kem::MlKem1024, pk_bytes),
        // detect_kem_from_pub_key only returns ML-KEM variants, so DSA variants are unreachable
        _ => unreachable!(),
    };
    let ss_bytes = Zeroizing::new(ss_bytes_raw);

    let ct_encoded = encode_output(&ct_bytes, out_format, algo.output_label());

    let ss_len = ss_bytes.len();
    let ss_encoded = encode_output(&ss_bytes, out_format, "SHARED SECRET");
    drop(ss_bytes); // zeroize shared secret bytes immediately after encoding

    // Written before the ciphertext leaves, so that a secret file that cannot be written fails
    // first; renamed into place only afterwards, so that a failed ciphertext output leaves an
    // existing secret file as it was.
    let pending_secret = reserved_secret
        .map(|reserved| reserved.write(&ss_encoded))
        .transpose()?;

    if let (Some(out_path), Some(ciphertext)) = (output, ciphertext) {
        ciphertext
            .write(ct_encoded.as_bytes())
            .context("Failed to write ciphertext")?;
        // Aliases of the ciphertext file that only resolve once it exists (a symlink to a missing
        // target, a Windows trailing dot) pass the check made before the file was written.
        if let Some(sf_path) = secret_file {
            ensure_distinct_from_secret_file(sf_path, "--output", out_path)
                .context("The ciphertext was written, but the shared secret was not saved")?;
        }
    } else {
        // Not println!: its panic on a failed write (a closed pipe) aborts in release builds,
        // which would skip the removal of the uncommitted secret file.
        let mut stdout = io::stdout().lock();
        writeln!(stdout, "{}", ct_encoded.as_str())
            .and_then(|()| stdout.flush())
            .context("Failed to write ciphertext to stdout")?;
    }

    if let Some(pending) = pending_secret {
        pending.commit()?;
    } else {
        write_secret_to_stderr("Shared secret", &ss_encoded)
            .context("Failed to write shared secret to stderr")?;
    }
    drop(ss_encoded); // zeroize encoded shared secret immediately after output

    // Only after the commit: eprintln! panics when stderr cannot be written, and the abort in
    // release builds would leave the uncommitted secret file behind.
    if verbose {
        if let Some(out_path) = output {
            eprintln!("Ciphertext written to: {}", out_path.display());
            eprintln!("Ciphertext size: {} bytes", ct_bytes.len());
        }
        if let Some(sf_path) = secret_file {
            eprintln!("Shared secret written to: {}", sf_path.display());
        }
        eprintln!("Shared secret size: {} bytes", ss_len);
    }

    Ok(())
}
