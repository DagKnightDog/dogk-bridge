//! DOGK KCC-20 genesis with on-chain token details (KCC-23 draft).
//!
//! Dropped into `engine/crates/checks/tests/` of the KCC-20 reference study at 4d111ff, like
//! `dogk_payout.rs`. Builds, signs and judges two transactions by the node rules; sends nothing.
//!
//! ```text
//! 1. details   input 0  a plain coin of the issuer
//!              output 0 one plain coin back to the issuer (the coin the token is born from)
//!              payload  0x00 + UTF-8 JSON {"name","symbol","decimals","image","image_hash"}
//! 2. genesis   input 0  output 0 of the details transaction (the authorizing outpoint)
//!              output 0 the bridge reserve: KCC-20 coin of the issuer holding the whole supply,
//!                       bound to input 0 under the covenant id
//!              output 1 change back to the issuer
//! ```
//!
//! The covenant id commits to the outpoint spent at genesis, and that outpoint's transaction id
//! commits to the payload, so the details are tied to this token id for good. The details
//! transaction has one output only, so the details bind to one token and nothing else.
//!
//! Environment of a real run: `DOGK_GENESIS_INPUT` (request, `dogk-genesis-request/1`),
//! `DOGK_GENESIS_OUTPUT` (result, `dogk-genesis/1`, must not exist), `DOGK_ISSUER_KEY_FILE`.
//! Without `DOGK_GENESIS_INPUT`: a self-test with a made-up key and coin.

use std::fs;
use std::path::{Path, PathBuf};

use checks::{Harness, Outcome};
use kaspa_consensus_core::Hash;
use kaspa_consensus_core::hashing::covenant_id::covenant_id;
use kaspa_consensus_core::hashing::sighash_type::SIG_HASH_ALL;
use kaspa_consensus_core::subnets::SubnetworkId;
use kaspa_consensus_core::tx::{
    CovenantBinding, ScriptPublicKey, Transaction, TransactionId, TransactionInput,
    TransactionOutpoint, TransactionOutput,
};
use kcc20_family::shapes::{SOMPI_PER_KAS, pay_to_public_key_script};
use kcc20_family::{
    ContractOutput, Kcc20State, LateBytes, OrdinaryInput, PlainOutput, Scenario, State, keys, raw,
};
use node_gate::GateParams;
use node_gate::verdict::Commitment;
use secp256k1::{Keypair, SECP256K1, SecretKey};
use serde_json::{Value, json};

const INPUT_ENV: &str = "DOGK_GENESIS_INPUT";
const OUTPUT_ENV: &str = "DOGK_GENESIS_OUTPUT";
const KEY_ENV: &str = "DOGK_ISSUER_KEY_FILE";
const REQUEST_FORMAT: &str = "dogk-genesis-request/1";
const RESULT_FORMAT: &str = "dogk-genesis/1";
const NETWORK: &str = "testnet-10";
const MIN_FEERATE: u64 = 100;

fn gate_for(network: &str) -> Option<(&'static str, GateParams)> {
    match network {
        "testnet-10" => Some(("kaspa-testnet-10", GateParams::testnet10())),
        "mainnet" => Some(("kaspa-mainnet", GateParams::mainnet())),
        _ => None,
    }
}
const FEE_ROUNDS: usize = 6;
const HARD_FEE_CAP: u64 = 2 * SOMPI_PER_KAS;
/// The codec byte of a KCC-23 payload: plain UTF-8 JSON follows.
const CODEC_JSON: u8 = 0x00;
const MAX_METADATA: usize = 16 * 1024;

const ISSUER: u8 = 0x61;
const TEST_ISSUER: u8 = 0x71;

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

fn unhex(text: &str) -> Option<Vec<u8>> {
    if !text.len().is_multiple_of(2) || !text.is_ascii() {
        return None;
    }
    (0..text.len())
        .step_by(2)
        .map(|at| u8::from_str_radix(&text[at..at + 2], 16).ok())
        .collect()
}

fn hex32(text: &str, what: &str) -> Result<[u8; 32], String> {
    unhex(text)
        .and_then(|bytes| <[u8; 32]>::try_from(bytes).ok())
        .ok_or_else(|| format!("{what} is not 64 hex characters"))
}

fn x_only_of(secret_key: &SecretKey) -> [u8; 32] {
    Keypair::from_secret_key(SECP256K1, secret_key)
        .x_only_public_key()
        .0
        .serialize()
}

fn load_key(path: &Path) -> Result<SecretKey, String> {
    let text = fs::read_to_string(path)
        .map_err(|error| format!("{KEY_ENV}: the key file cannot be read ({:?})", error.kind()))?;
    let text = text.trim();
    if text.len() != 64 || !text.bytes().all(|byte| byte.is_ascii_hexdigit()) {
        return Err(format!("{KEY_ENV}: the key file does not hold 64 hex characters"));
    }
    let bytes = unhex(text).ok_or_else(|| format!("{KEY_ENV}: the key file is not hex"))?;
    SecretKey::from_slice(&bytes)
        .map_err(|_| format!("{KEY_ENV}: the 32 bytes are not a valid secret key"))
}

// ---------------------------------------------------------------------------------------
// Request
// ---------------------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct Request {
    network: String,
    feerate: u64,
    fee_cap: u64,
    coin_value: u64,
    supply: i64,
    /// The exact JSON text that goes after the codec byte.
    metadata: String,
    funding_txid: [u8; 32],
    funding_index: u32,
    funding_value: u64,
}

fn check_metadata(text: &str) -> Result<(), String> {
    if text.len() + 1 > MAX_METADATA {
        return Err("the metadata is over 16 KB".to_string());
    }
    let value: Value =
        serde_json::from_str(text).map_err(|error| format!("the metadata is not JSON: {error}"))?;
    let object = value.as_object().ok_or("the metadata is not a JSON object")?;
    let name = object.get("name").and_then(Value::as_str);
    let symbol = object.get("symbol").and_then(Value::as_str);
    if name.is_none() && symbol.is_none() {
        return Err("the metadata needs a name or a symbol".to_string());
    }
    if name.is_some_and(|name| name.chars().count() > 48) {
        return Err("the name is over 48 characters".to_string());
    }
    if symbol.is_some_and(|symbol| symbol.chars().count() > 12) {
        return Err("the symbol is over 12 characters".to_string());
    }
    if let Some(decimals) = object.get("decimals") {
        if decimals.as_u64().is_none_or(|d| d > 18) {
            return Err("decimals is not a whole number from 0 to 18".to_string());
        }
    }
    Ok(())
}

fn parse_request(text: &str) -> Result<Request, String> {
    let doc: Value =
        serde_json::from_str(text).map_err(|error| format!("the request is not JSON: {error}"))?;
    let text_of = |field: &str| -> Result<&str, String> {
        doc[field].as_str().ok_or_else(|| format!("the request has no text field `{field}`"))
    };
    let number_of = |field: &str| -> Result<u64, String> {
        doc[field].as_u64().ok_or_else(|| format!("the request has no whole number `{field}`"))
    };
    if text_of("format")? != REQUEST_FORMAT {
        return Err(format!("the request is not `{REQUEST_FORMAT}`"));
    }
    let metadata = text_of("metadata")?.to_string();
    check_metadata(&metadata)?;
    let funding = &doc["funding"];
    Ok(Request {
        network: text_of("network")?.to_string(),
        feerate: number_of("feerate")?,
        fee_cap: number_of("fee_cap")?,
        coin_value: number_of("coin_value")?,
        supply: doc["supply"]
            .as_i64()
            .filter(|supply| *supply > 0)
            .ok_or("supply is not a positive whole number")?,
        metadata,
        funding_txid: hex32(funding["transaction_id"].as_str().unwrap_or(""), "funding.transaction_id")?,
        funding_index: funding["index"]
            .as_u64()
            .and_then(|index| u32::try_from(index).ok())
            .ok_or("funding.index is not an output index")?,
        funding_value: funding["value"].as_u64().ok_or("funding.value is not a whole number")?,
    })
}

// ---------------------------------------------------------------------------------------
// Judging and settling a transaction
// ---------------------------------------------------------------------------------------

#[derive(Clone, Copy, Debug)]
struct Numbers {
    compute_mass: u64,
    transient_mass: u64,
    storage_mass: u64,
    fee_mass: u64,
    fee_floor: u64,
}

impl Numbers {
    fn of(outcome: &Outcome) -> Option<Self> {
        let masses = outcome.masses.as_ref()?;
        Some(Self {
            compute_mass: masses.compute_mass,
            transient_mass: masses.transient_mass,
            storage_mass: masses.calculated_storage_mass?,
            fee_mass: outcome.mempool.fee_mass?,
            fee_floor: outcome.mempool.minimum_fee?,
        })
    }
}

fn refusal_of(outcome: &Outcome) -> Option<String> {
    if !outcome.scripts.disagreements.is_empty() {
        return Some(format!("the two script runs disagree: {:?}", outcome.scripts.disagreements));
    }
    if !outcome.scripts_accept() {
        return Some(format!("scripts refuse inputs {:?}", outcome.scripts.refused_inputs));
    }
    if !outcome.consensus.accepted {
        return Some(format!(
            "consensus refuses: {}",
            outcome.consensus.refusal.as_ref().map(|r| format!("{} ({})", r.rule, r.message)).unwrap_or_default()
        ));
    }
    if !outcome.consensus.block.accepted {
        return Some(format!(
            "a block with it is refused: {}",
            outcome.consensus.block.refusal.as_ref().map(|r| format!("{} ({})", r.rule, r.message)).unwrap_or_default()
        ));
    }
    if !outcome.mempool.accepted {
        return Some(format!(
            "the mempool refuses: {}",
            outcome.mempool.first_refusal.as_ref().map(|r| format!("{} ({})", r.rule, r.message)).unwrap_or_default()
        ));
    }
    None
}

fn p2pk_signature(handle: u8) -> LateBytes {
    LateBytes::from_tx(move |ctx| {
        raw::push(&keys::schnorr_signature(ctx, &keys::keypair(handle), SIG_HASH_ALL))
            .expect("a 65-byte push always fits a script")
    })
}

/// A transaction accepted by every layer, with the fee of the fee rule.
struct Judged {
    tx: Transaction,
    outcome: Outcome,
    numbers: Numbers,
    fee: u64,
}

fn settle(
    harness: &Harness,
    feerate: u64,
    name: &str,
    build: impl Fn(u64) -> Option<Scenario>,
) -> Result<Judged, String> {
    let run = |fee: u64| -> Result<(Outcome, Numbers, u64), String> {
        let scenario = build(fee).ok_or_else(|| format!("{name}: the coin does not cover a fee of {fee}"))?;
        let outcome = harness.run(&scenario);
        let numbers = Numbers::of(&outcome).ok_or_else(|| {
            format!("{name}: the gate gives no masses; {}", refusal_of(&outcome).unwrap_or_default())
        })?;
        let wanted = feerate
            .checked_mul(numbers.fee_mass.max(numbers.storage_mass))
            .ok_or_else(|| format!("{name}: the fee does not fit 64 bits"))?;
        Ok((outcome, numbers, wanted))
    };
    let (mut fee, mut before) = (0u64, 0u64);
    let mut found = None;
    for _ in 0..FEE_ROUNDS {
        let (outcome, numbers, wanted) = run(fee)?;
        if wanted == fee {
            found = Some((outcome, numbers));
            break;
        }
        before = fee;
        fee = wanted;
    }
    let (outcome, numbers) = match found {
        Some(found) => found,
        None => {
            fee = fee.max(before);
            let (outcome, numbers, wanted) = run(fee)?;
            if fee < wanted {
                return Err(format!("{name}: the fee did not settle"));
            }
            (outcome, numbers)
        }
    };
    if let Some(refusal) = refusal_of(&outcome) {
        return Err(format!("{name}: {refusal}"));
    }
    if fee < numbers.fee_floor {
        return Err(format!("{name}: the fee {fee} is below the floor {}", numbers.fee_floor));
    }
    assert_eq!(outcome.consensus.fee, Some(fee), "{name}: the fee a node sees");
    let mut tx = outcome.committed_tx.clone();
    tx.set_storage_mass(numbers.storage_mass);
    tx.finalize();
    Ok(Judged { tx, outcome, numbers, fee })
}

fn entry_json(judged: &Judged) -> Value {
    let tx = &judged.tx;
    let outcome = &judged.outcome;
    let inputs: Vec<Value> = tx
        .inputs
        .iter()
        .enumerate()
        .map(|(index, input)| {
            let utxo = &outcome.assembled.utxos[index];
            let (sig_op_count, compute_budget) = match outcome.inputs[index].commitment {
                Commitment::ComputeBudget(budget) => (0u8, budget),
                Commitment::SigOpCount(count) => (count, 0u16),
            };
            json!({
                "transaction_id": input.previous_outpoint.transaction_id.to_string(),
                "index": input.previous_outpoint.index,
                "sequence": input.sequence,
                "sig_op_count": sig_op_count,
                "compute_budget": compute_budget,
                "signature_script": hex(&input.signature_script),
                "spends": {
                    "value": utxo.amount,
                    "script_public_key_version": utxo.script_public_key.version(),
                    "script_public_key": hex(utxo.script_public_key.script()),
                    "covenant_id": utxo.covenant_id.map(|id| id.to_string()),
                },
            })
        })
        .collect();
    let outputs: Vec<Value> = tx
        .outputs
        .iter()
        .map(|output| {
            json!({
                "value": output.value,
                "script_public_key_version": output.script_public_key.version(),
                "script_public_key": hex(output.script_public_key.script()),
                "covenant_binding": output.covenant.map(|binding| json!({
                    "authorizing_input": binding.authorizing_input,
                    "covenant_id": binding.covenant_id.to_string(),
                })),
            })
        })
        .collect();
    let numbers = &judged.numbers;
    json!({
        "transaction_id": tx.id().to_string(),
        "version": tx.version,
        "lock_time": tx.lock_time,
        "subnetwork_id": hex(tx.subnetwork_id.as_ref()),
        "gas": tx.gas,
        "payload": hex(&tx.payload),
        "mass": tx.storage_mass(),
        "inputs": inputs,
        "outputs": outputs,
        "fee": judged.fee,
        "fee_floor": numbers.fee_floor,
        "masses": {
            "compute_mass": numbers.compute_mass,
            "transient_mass": numbers.transient_mass,
            "calculated_storage_mass": numbers.storage_mass,
            "fee_mass": numbers.fee_mass,
        },
    })
}

fn rebuilt_from_the_entry(entry: &Value) -> Transaction {
    let number = |value: &Value| value.as_u64().expect("a whole number");
    let bytes = |value: &Value| unhex(value.as_str().expect("hex text")).expect("hex");
    let hash = |value: &Value| Hash::from_bytes(<[u8; 32]>::try_from(bytes(value)).expect("32 bytes"));
    let version = u16::try_from(number(&entry["version"])).expect("a version");
    let inputs = entry["inputs"]
        .as_array()
        .expect("inputs")
        .iter()
        .map(|input| {
            let outpoint = TransactionOutpoint::new(
                hash(&input["transaction_id"]),
                u32::try_from(number(&input["index"])).expect("an index"),
            );
            let script = bytes(&input["signature_script"]);
            let sequence = number(&input["sequence"]);
            if version >= 1 {
                TransactionInput::new_with_compute_budget(
                    outpoint,
                    script,
                    sequence,
                    u16::try_from(number(&input["compute_budget"])).expect("a budget"),
                )
            } else {
                TransactionInput::new(outpoint, script, sequence, u8::try_from(number(&input["sig_op_count"])).expect("a count"))
            }
        })
        .collect();
    let outputs = entry["outputs"]
        .as_array()
        .expect("outputs")
        .iter()
        .map(|output| {
            let binding = &output["covenant_binding"];
            let binding = (!binding.is_null()).then(|| {
                CovenantBinding::new(
                    u16::try_from(number(&binding["authorizing_input"])).expect("an input"),
                    hash(&binding["covenant_id"]),
                )
            });
            TransactionOutput::with_covenant(
                number(&output["value"]),
                ScriptPublicKey::from_vec(
                    u16::try_from(number(&output["script_public_key_version"])).expect("a version"),
                    bytes(&output["script_public_key"]),
                ),
                binding,
            )
        })
        .collect();
    let subnetwork = <[u8; 20]>::try_from(bytes(&entry["subnetwork_id"])).expect("a subnetwork id");
    let tx = Transaction::new(
        version,
        inputs,
        outputs,
        number(&entry["lock_time"]),
        SubnetworkId::from(subnetwork),
        number(&entry["gas"]),
        bytes(&entry["payload"]),
    );
    tx.set_storage_mass(number(&entry["mass"]));
    tx
}

fn checked_entry(judged: &Judged, name: &str) -> Value {
    let entry = entry_json(judged);
    let rebuilt = rebuilt_from_the_entry(&entry);
    assert_eq!(rebuilt.id(), judged.tx.id(), "{name}: the id of the transaction as the entry holds it");
    assert_eq!(rebuilt, judged.tx, "{name}: the entry holds the transaction the gate judged");
    entry
}

// ---------------------------------------------------------------------------------------
// The two transactions
// ---------------------------------------------------------------------------------------

fn build(harness: &Harness, request: &Request, issuer: u8) -> Result<Value, String> {
    let (expected, _) = gate_for(&request.network)
        .ok_or_else(|| format!("unknown network `{}`", request.network))?;
    let gate = harness.node.params.network_name();
    if gate != expected {
        return Err(format!("the node rules are those of `{gate}`, not `{expected}`"));
    }
    if request.feerate < MIN_FEERATE {
        return Err(format!("the fee rate {} is below {MIN_FEERATE}", request.feerate));
    }
    if request.coin_value == 0 {
        return Err("the coin value is 0".to_string());
    }
    check_metadata(&request.metadata)?;
    let fee_cap = request.fee_cap.min(HARD_FEE_CAP);
    let owner = keys::x_only(issuer);
    let issuer_script = pay_to_public_key_script(&owner);
    let mut payload = vec![CODEC_JSON];
    payload.extend_from_slice(request.metadata.as_bytes());

    // 1. The details transaction: the funding coin back to the issuer, with the payload.
    let funding = TransactionOutpoint::new(TransactionId::from_bytes(request.funding_txid), request.funding_index);
    let details = settle(harness, request.feerate, "details", |fee| {
        let mut scenario = Scenario::new("dogk token details");
        scenario.push_ordinary_input(
            OrdinaryInput::new(issuer_script.clone(), request.funding_value, funding, p2pk_signature(issuer))
                .labelled("issuer funding coin"),
        );
        let value = request.funding_value.checked_sub(fee)?;
        scenario.push_plain_output(PlainOutput::new(issuer_script.clone(), value));
        scenario.payload = payload.clone();
        Some(scenario)
    })?;
    assert_eq!(details.tx.inputs.len(), 1);
    assert_eq!(details.tx.outputs.len(), 1, "the details transaction has one output only");
    assert!(details.tx.outputs[0].covenant.is_none());
    assert_eq!(details.tx.outputs[0].script_public_key, issuer_script);
    assert_eq!(details.tx.payload, payload, "the payload is the codec byte and the metadata");
    assert!(details.tx.version >= 1, "a version-1 transaction commits to its payload in its id");
    let born_from = TransactionOutpoint::new(details.tx.id(), 0);
    let born_value = details.tx.outputs[0].value;

    // 2. The genesis: the whole supply in one KCC-20 coin of the issuer, the bridge reserve.
    let reserve = Kcc20State::new(owner, request.supply);
    let family = &*harness.family;
    let reserve_script = family
        .script_public_key(&State::from(reserve.clone()))
        .expect("the reserve state");
    let unbound = TransactionOutput::with_covenant(request.coin_value, reserve_script.clone(), None);
    let covenant = covenant_id(born_from, std::iter::once((0u32, &unbound)));
    let genesis = settle(harness, request.feerate, "genesis", |fee| {
        let mut scenario = Scenario::new("dogk genesis");
        scenario.push_ordinary_input(
            OrdinaryInput::new(issuer_script.clone(), born_value, born_from, p2pk_signature(issuer))
                .labelled("details output 0"),
        );
        scenario.push_contract_output(ContractOutput::new(
            reserve.clone(),
            request.coin_value,
            Some(CovenantBinding::new(0, covenant)),
        ));
        let change = scenario.total_in().checked_sub(scenario.total_out())?.checked_sub(fee)?;
        scenario.push_plain_output(PlainOutput::new(issuer_script.clone(), change));
        Some(scenario)
    })?;
    let tx = &genesis.tx;
    assert_eq!(tx.inputs.len(), 1);
    assert_eq!(tx.inputs[0].previous_outpoint, born_from, "genesis spends the details output");
    assert_eq!(tx.outputs.len(), 2);
    assert_eq!(tx.outputs[0].script_public_key, reserve_script, "output 0 is the reserve");
    assert_eq!(
        tx.outputs[0].covenant.map(|b| (b.authorizing_input, b.covenant_id)),
        Some((0, covenant)),
        "the reserve is bound to input 0 under the covenant id"
    );
    assert_eq!(tx.outputs[0].value, request.coin_value);
    assert!(tx.outputs[1].covenant.is_none());
    assert_eq!(tx.outputs[1].script_public_key, issuer_script);
    assert!(tx.payload.is_empty());
    // The id once more, from the finished transaction, as a node derives it.
    let group: Vec<(u32, &TransactionOutput)> = tx
        .outputs
        .iter()
        .enumerate()
        .filter(|(_, output)| output.covenant.is_some())
        .map(|(index, output)| (index as u32, output))
        .collect();
    assert_eq!(covenant_id(tx.inputs[0].previous_outpoint, group.into_iter()), covenant);

    let fees = details.fee + genesis.fee;
    if fees > fee_cap {
        return Err(format!("the fees {fees} are above the cap {fee_cap}"));
    }
    let genesis_id = tx.id().to_string();
    Ok(json!({
        "format": RESULT_FORMAT,
        "network": request.network,
        "issuer": hex(&owner),
        "metadata": request.metadata,
        "covenant_id": covenant.to_string(),
        "fees": fees,
        "details": checked_entry(&details, "details"),
        "genesis": checked_entry(&genesis, "genesis"),
        "reserve": {
            "transaction_id": genesis_id,
            "index": 0,
            "value": request.coin_value,
            "amount": request.supply,
            "script_public_key_version": reserve_script.version(),
            "script_public_key": hex(reserve_script.script()),
        },
        "change": {
            "transaction_id": genesis_id,
            "index": 1,
            "value": tx.outputs[1].value,
        },
    }))
}

fn real_run(input: &Path) -> Result<PathBuf, String> {
    let path_of = |variable: &str| -> Result<PathBuf, String> {
        match std::env::var_os(variable) {
            Some(value) if !value.is_empty() => Ok(PathBuf::from(value)),
            _ => Err(format!("{variable} is not set")),
        }
    };
    let output = path_of(OUTPUT_ENV)?;
    let key = load_key(&path_of(KEY_ENV)?)?;
    let request = parse_request(
        &fs::read_to_string(input).map_err(|error| format!("{INPUT_ENV}: cannot read: {error}"))?,
    )?;
    keys::register_key(ISSUER, key);
    assert_eq!(keys::x_only(ISSUER), x_only_of(&key));
    let (_, gate) = gate_for(&request.network).ok_or_else(|| format!("unknown network `{}`", request.network))?;
    let harness = Harness::pinned().with_node(gate);
    let result = build(&harness, &request, ISSUER)?;
    let again = build(&harness, &request, ISSUER)?;
    assert_eq!(result, again, "two builds give the same transactions");
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&output)
        .map_err(|error| format!("{OUTPUT_ENV}: cannot create {} ({error})", output.display()))?;
    std::io::Write::write_all(&mut file, (serde_json::to_string_pretty(&result).expect("json") + "\n").as_bytes())
        .map_err(|error| format!("{OUTPUT_ENV}: cannot write ({error})"))?;
    println!("genesis written to {}: covenant {}, fees {}", output.display(), result["covenant_id"], result["fees"]);
    Ok(output)
}

// ---------------------------------------------------------------------------------------
// Self-test
// ---------------------------------------------------------------------------------------

const SUPPLY: i64 = 227_000_000_000_000_000;
const METADATA: &str = r#"{"name":"DagKnight Dog","symbol":"DOGK","decimals":8,"image":"https://dagknightdog.com/dogk-logo.jpg","image_hash":"8220acf984f9cd4ae599a1c433ee995ad6eecbe28ee37fb44ad226254ce2e4b3"}"#;

fn made_up_request(feerate: u64) -> Request {
    Request {
        network: NETWORK.to_string(),
        feerate,
        fee_cap: HARD_FEE_CAP,
        coin_value: SOMPI_PER_KAS / 2,
        supply: SUPPLY,
        metadata: METADATA.to_string(),
        funding_txid: *blake3::hash(b"dogk genesis self-test funding").as_bytes(),
        funding_index: 0,
        funding_value: 5 * SOMPI_PER_KAS,
    }
}

fn self_test() {
    let key = SecretKey::from_slice(blake3::hash(b"dogk genesis self-test issuer").as_bytes()).expect("a key");
    keys::register_key(TEST_ISSUER, key);
    let harness = Harness::pinned();
    for feerate in [100, 955] {
        let request = made_up_request(feerate);
        let result = build(&harness, &request, TEST_ISSUER)
            .unwrap_or_else(|error| panic!("genesis at fee rate {feerate}: {error}"));
        let payload = result["details"]["payload"].as_str().expect("payload");
        assert_eq!(payload, format!("00{}", hex(METADATA.as_bytes())));
        assert_eq!(result["reserve"]["amount"], SUPPLY);
        assert_eq!(
            result["genesis"]["inputs"][0]["transaction_id"],
            result["details"]["transaction_id"],
            "genesis spends the details transaction"
        );
        println!(
            "  genesis self-test at fee rate {feerate}: covenant {}, details fee {}, genesis fee {}",
            result["covenant_id"], result["details"]["fee"], result["genesis"]["fee"]
        );
        // Other details give another token id: the details are part of the identity.
        let other = Request { metadata: METADATA.replace("DOGK", "DOGX"), ..request.clone() };
        let other = build(&harness, &other, TEST_ISSUER).expect("other details");
        assert_ne!(other["covenant_id"], result["covenant_id"]);
    }
    for bad in [
        "not json",
        "[1,2]",
        r#"{"decimals":8}"#,
        r#"{"name":"x","decimals":19}"#,
        r#"{"symbol":"THIRTEEN_CHAR"}"#,
    ] {
        let request = Request { metadata: bad.to_string(), ..made_up_request(100) };
        assert!(build(&harness, &request, TEST_ISSUER).is_err(), "bad metadata {bad} is refused");
    }
    let mainnet = Request { network: "mainnet".to_string(), ..made_up_request(100) };
    assert!(build(&harness, &mainnet, TEST_ISSUER).is_err(), "mainnet request on testnet rules");
    // The mainnet genesis itself: the exact KRC-20 DOGK supply, judged by mainnet rules.
    let rules = Harness::pinned().with_node(GateParams::mainnet());
    let real = Request { network: "mainnet".to_string(), feerate: 100, supply: 226_691_327_126_720_000, ..made_up_request(100) };
    let result = build(&rules, &real, TEST_ISSUER).unwrap_or_else(|error| panic!("mainnet genesis: {error}"));
    println!("  mainnet genesis at fee rate 100: fees {}, reserve {}", result["fees"], result["reserve"]["amount"]);
}

#[test]
fn a_genesis_with_details_is_built_and_judged_by_the_node_rules() {
    if !checks::mutation::mode().is_plain() {
        return;
    }
    match std::env::var_os(INPUT_ENV).filter(|value| !value.is_empty()) {
        Some(input) => {
            if let Err(error) = real_run(Path::new(&input)) {
                panic!("no genesis was written: {error}");
            }
        }
        None => self_test(),
    }
}
