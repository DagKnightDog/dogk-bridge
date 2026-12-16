//! DOGK bridge payout: one KCC-20 transfer out of the bridge reserve.
//!
//! This file is dropped into `engine/crates/checks/tests/` of
//! github.com/0xlegacydag/kaspa-kcc20-reference-study at 4d111ff (see `payout/README.md` and
//! the workflow of this repository). Like `launch_real.rs` there, it sends nothing: it builds
//! and signs one transaction in memory, puts it to the node rules of `node-gate`, and writes it
//! to a file. `bridge/payout.py` reads that file, checks it again against the node's own UTXO
//! entries, and submits it.
//!
//! The transaction (one per burn):
//!
//! ```text
//! input 0   the reserve token coin (KCC-20, owned by the issuer key)    -- Transfer, issuer signs
//! input 1   a plain coin of the issuer that pays the fee and the deposit
//! output 0  token coin of the holder:  `amount` tokens                  -- bound to input 0
//! output 1  token coin of the reserve: reserve - `amount` tokens        -- bound to input 0
//! output 2  change back to the issuer
//! ```
//!
//! Environment of a real run:
//!
//! - `DOGK_PAYOUT_INPUT`: the request, format `dogk-payout-request/1` (see `payout/README.md`);
//! - `DOGK_PAYOUT_OUTPUT`: where the result goes, format `dogk-payout/1`; it must not exist;
//! - `DOGK_ISSUER_KEY_FILE`: 64 hex characters, the key that owns the reserve and the payer
//!   coin. The key never reaches an output, a message or a file.
//!
//! Without `DOGK_PAYOUT_INPUT` the test is a self-test with made-up keys and coins: two
//! payouts in a row (the second spends what the first created), and two forbidden moves that
//! the scripts must refuse.

use std::fs;
use std::path::{Path, PathBuf};

use checks::{Harness, Outcome};
use kaspa_consensus_core::Hash;
use kaspa_consensus_core::hashing::sighash_type::SIG_HASH_ALL;
use kaspa_consensus_core::subnets::SubnetworkId;
use kaspa_consensus_core::tx::{
    CovenantBinding, ScriptPublicKey, Transaction, TransactionId, TransactionInput,
    TransactionOutpoint, TransactionOutput,
};
use kcc20_family::shapes::{SOMPI_PER_KAS, pay_to_public_key_script};
use kcc20_family::states::{OWNER_P2PK_SCHNORR, OWNER_P2PKH_ECDSA};
use kcc20_family::{
    Arg, Call, ContractInput, ContractOutput, Entry, EntryRole, Kcc20State, LateBytes,
    OrdinaryInput, PlainOutput, Scenario, State, keys, raw, witness,
};
use node_gate::GateParams;
use node_gate::verdict::Commitment;
use secp256k1::{Keypair, SECP256K1, SecretKey};
use serde_json::{Value, json};

const INPUT_ENV: &str = "DOGK_PAYOUT_INPUT";
const OUTPUT_ENV: &str = "DOGK_PAYOUT_OUTPUT";
const KEY_ENV: &str = "DOGK_ISSUER_KEY_FILE";

const REQUEST_FORMAT: &str = "dogk-payout-request/1";
const RESULT_FORMAT: &str = "dogk-payout/1";

const NETWORK: &str = "testnet-10";

/// The node rules a network is judged by: (request network, gate network name, gate).
fn gate_for(network: &str) -> Option<(&'static str, GateParams)> {
    match network {
        "testnet-10" => Some(("kaspa-testnet-10", GateParams::testnet10())),
        "mainnet" => Some(("kaspa-mainnet", GateParams::mainnet())),
        _ => None,
    }
}

/// The least fee rate this builder accepts, in sompi per gram; the gate's own mempool floor
/// is checked on top.
const MIN_FEERATE: u64 = 100;
/// The most plain coins swept into one payout besides the paying coin.
const MAX_SWEEP: usize = 10;
/// Rounds of the fee fixed point before the larger of the last two candidates is taken.
const FEE_ROUNDS: usize = 6;
/// No payout may pay more than this in fees, whatever the request says.
const HARD_FEE_CAP: u64 = 2 * SOMPI_PER_KAS;

/// Key handles. Real run and self-test never share a process, but keep them apart anyway.
const ISSUER: u8 = 0x41;
const TEST_ISSUER: u8 = 0x51;
const TEST_HOLDER: u8 = 0x52;

// ---------------------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------------------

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
// The request
// ---------------------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq)]
struct CoinRef {
    transaction_id: [u8; 32],
    index: u32,
    value: u64,
}

impl CoinRef {
    fn outpoint(&self) -> TransactionOutpoint {
        TransactionOutpoint::new(TransactionId::from_bytes(self.transaction_id), self.index)
    }

    fn parse(object: &Value, what: &str) -> Result<Self, String> {
        if !object.is_object() {
            return Err(format!("the request has no `{what}`"));
        }
        Ok(Self {
            transaction_id: hex32(
                object["transaction_id"].as_str().unwrap_or(""),
                &format!("{what}.transaction_id"),
            )?,
            index: object["index"]
                .as_u64()
                .and_then(|index| u32::try_from(index).ok())
                .ok_or_else(|| format!("{what}.index is not an output index"))?,
            value: object["value"]
                .as_u64()
                .ok_or_else(|| format!("{what}.value is not a whole number"))?,
        })
    }
}

#[derive(Clone, Debug, PartialEq)]
struct Request {
    network: String,
    burn_txid: String,
    feerate: u64,
    fee_cap: u64,
    coin_value: u64,
    covenant_id: [u8; 32],
    reserve: CoinRef,
    reserve_amount: i64,
    payer: CoinRef,
    /// More plain coins of the issuer swept into the change (holders' deposits).
    sweep: Vec<CoinRef>,
    /// The holder's key: 32-byte x-only (Schnorr address) or 33-byte compressed (ECDSA address).
    recipient: Vec<u8>,
    /// OWNER_P2PK_SCHNORR (the key is the owner) or OWNER_P2PKH_ECDSA (BLAKE3 of the key is).
    recipient_scheme: u8,
    amount: i64,
}

fn parse_request(text: &str) -> Result<Request, String> {
    let doc: Value =
        serde_json::from_str(text).map_err(|error| format!("the request is not JSON: {error}"))?;
    let text_of = |field: &str| -> Result<&str, String> {
        doc[field]
            .as_str()
            .ok_or_else(|| format!("the request has no text field `{field}`"))
    };
    let number_of = |field: &str| -> Result<u64, String> {
        doc[field]
            .as_u64()
            .ok_or_else(|| format!("the request has no whole number `{field}`"))
    };
    let format = text_of("format")?;
    if format != REQUEST_FORMAT {
        return Err(format!("the request has format `{format}`, not `{REQUEST_FORMAT}`"));
    }
    let tokens = |value: &Value, what: &str| -> Result<i64, String> {
        value
            .as_i64()
            .filter(|amount| *amount >= 0)
            .ok_or_else(|| format!("{what} is not a whole number of tokens"))
    };
    let burn_txid = text_of("burn_txid")?.to_string();
    hex32(&burn_txid, "burn_txid")?;
    Ok(Request {
        network: text_of("network")?.to_string(),
        burn_txid,
        feerate: number_of("feerate")?,
        fee_cap: number_of("fee_cap")?,
        coin_value: number_of("coin_value")?,
        covenant_id: hex32(text_of("covenant_id")?, "covenant_id")?,
        reserve: CoinRef::parse(&doc["reserve"], "reserve")?,
        reserve_amount: tokens(&doc["reserve"]["amount"], "reserve.amount")?,
        payer: CoinRef::parse(&doc["payer"], "payer")?,
        sweep: match doc["sweep"].as_array() {
            None => Vec::new(),
            Some(list) if list.len() <= MAX_SWEEP => list
                .iter()
                .enumerate()
                .map(|(i, coin)| CoinRef::parse(coin, &format!("sweep[{i}]")))
                .collect::<Result<_, _>>()?,
            Some(_) => return Err(format!("more than {MAX_SWEEP} coins to sweep")),
        },
        recipient: unhex(text_of("recipient")?).ok_or("recipient is not hex")?,
        recipient_scheme: match doc["recipient_scheme"].as_str().unwrap_or("schnorr") {
            "schnorr" => OWNER_P2PK_SCHNORR,
            "ecdsa" => OWNER_P2PKH_ECDSA,
            other => return Err(format!("unknown recipient_scheme `{other}`")),
        },
        amount: tokens(&doc["amount"], "amount")?,
    })
}

// ---------------------------------------------------------------------------------------
// Building one payout
// ---------------------------------------------------------------------------------------

/// What the gate measured of one transaction.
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

    fn charged_mass(&self) -> u64 {
        self.fee_mass.max(self.storage_mass)
    }
}

/// Why a node would not take the transaction; `None` when every layer accepts.
fn refusal_of(outcome: &Outcome) -> Option<String> {
    if !outcome.scripts.disagreements.is_empty() {
        return Some(format!(
            "the two script runs disagree: {:?}",
            outcome.scripts.disagreements
        ));
    }
    if !outcome.scripts_accept() {
        return Some(format!(
            "scripts refuse inputs {:?}",
            outcome.scripts.refused_inputs
        ));
    }
    if !outcome.consensus.accepted {
        return Some(format!(
            "consensus refuses: {}",
            outcome
                .consensus
                .refusal
                .as_ref()
                .map(|r| format!("{} ({})", r.rule, r.message))
                .unwrap_or_default()
        ));
    }
    if !outcome.consensus.block.accepted {
        return Some(format!(
            "a block with it is refused: {}",
            outcome
                .consensus
                .block
                .refusal
                .as_ref()
                .map(|r| format!("{} ({})", r.rule, r.message))
                .unwrap_or_default()
        ));
    }
    if !outcome.mempool.accepted {
        return Some(format!(
            "the mempool refuses: {}",
            outcome
                .mempool
                .first_refusal
                .as_ref()
                .map(|r| format!("{} ({})", r.rule, r.message))
                .unwrap_or_default()
        ));
    }
    None
}

fn p2pk_signature(handle: u8) -> LateBytes {
    LateBytes::from_tx(move |ctx| {
        raw::push(&keys::schnorr_signature(
            ctx,
            &keys::keypair(handle),
            SIG_HASH_ALL,
        ))
        .expect("a 65-byte push always fits a script")
    })
}

/// How a payout is built. The honest form is `Shape::default()`; the others are the forbidden
/// moves of the self-test.
#[derive(Clone, Copy, Debug, Default)]
struct Shape {
    /// Sign the reserve coin with this handle instead of the issuer's.
    signer: Option<u8>,
    /// Leave the reserve's amount unchanged: more tokens out than in.
    inflate: bool,
}

struct Payout<'a> {
    harness: &'a Harness,
    issuer: u8,
    request: &'a Request,
}

impl Payout<'_> {
    fn covenant(&self) -> Hash {
        Hash::from_bytes(self.request.covenant_id)
    }

    fn reserve_state(&self) -> Kcc20State {
        Kcc20State::new(keys::x_only(self.issuer), self.request.reserve_amount)
    }

    /// The holder's token coin: owned by the x-only key, or by BLAKE3 of the compressed key.
    fn holder_state(&self) -> Kcc20State {
        let request = self.request;
        if request.recipient_scheme == OWNER_P2PKH_ECDSA {
            let owner = witness::public_key_hash(&request.recipient);
            Kcc20State::new(owner, request.amount).with_owner(OWNER_P2PKH_ECDSA, owner)
        } else {
            let owner = <[u8; 32]>::try_from(request.recipient.as_slice()).expect("checked in build");
            Kcc20State::new(owner, request.amount)
        }
    }

    fn next_states(&self, shape: Shape) -> Vec<Kcc20State> {
        let request = self.request;
        let left = if shape.inflate {
            request.reserve_amount
        } else {
            request.reserve_amount - request.amount
        };
        vec![self.holder_state(), Kcc20State::new(keys::x_only(self.issuer), left)]
    }

    fn issuer_script(&self) -> ScriptPublicKey {
        pay_to_public_key_script(&keys::x_only(self.issuer))
    }

    fn scenario(&self, shape: Shape, fee: u64) -> Option<Scenario> {
        let request = self.request;
        let covenant = self.covenant();
        let next = self.next_states(shape);
        let signer = shape.signer.unwrap_or(self.issuer);
        let call = Call::typed(
            Entry::Transfer,
            vec![
                Arg::States(next.clone()),
                Arg::Bytes(witness::owner_key(signer, EntryRole::Leader, SIG_HASH_ALL)),
            ],
        );
        let mut scenario = Scenario::new(format!("payout for burn {}", request.burn_txid));
        scenario.push_contract_input(
            ContractInput::new(
                self.reserve_state(),
                request.reserve.value,
                Some(covenant),
                request.reserve.outpoint(),
                call,
            )
            .labelled("bridge reserve"),
        );
        scenario.push_ordinary_input(
            OrdinaryInput::new(
                self.issuer_script(),
                request.payer.value,
                request.payer.outpoint(),
                p2pk_signature(self.issuer),
            )
            .labelled("issuer coin that pays"),
        );
        for coin in &request.sweep {
            scenario.push_ordinary_input(
                OrdinaryInput::new(self.issuer_script(), coin.value, coin.outpoint(), p2pk_signature(self.issuer))
                    .labelled("issuer coin swept in"),
            );
        }
        for state in next {
            scenario.push_contract_output(ContractOutput::new(
                state,
                request.coin_value,
                Some(CovenantBinding::new(0, covenant)),
            ));
        }
        let change = scenario
            .total_in()
            .checked_sub(scenario.total_out())?
            .checked_sub(fee)?;
        scenario.push_plain_output(PlainOutput::new(self.issuer_script(), change));
        Some(scenario)
    }

    /// The honest payout with the fee of the fee rule (fee rate times the larger of fee mass
    /// and storage mass), found by fixed point as in `launch_real.rs`.
    fn settle(&self) -> Result<(Outcome, Numbers, u64), String> {
        let build = |fee: u64| -> Result<(Outcome, Numbers, u64), String> {
            let scenario = self.scenario(Shape::default(), fee).ok_or_else(|| {
                format!(
                    "the payer coin of {} sompi does not cover the deposit and a fee of {fee}",
                    self.request.payer.value
                )
            })?;
            let outcome = self.harness.run(&scenario);
            let numbers = Numbers::of(&outcome).ok_or_else(|| {
                format!(
                    "the gate gives no masses or no fee floor; {}",
                    refusal_of(&outcome).unwrap_or_default()
                )
            })?;
            let wanted = self
                .request
                .feerate
                .checked_mul(numbers.charged_mass())
                .ok_or("the fee does not fit 64 bits")?;
            Ok((outcome, numbers, wanted))
        };
        let (mut fee, mut before) = (0u64, 0u64);
        for _ in 0..FEE_ROUNDS {
            let (outcome, numbers, wanted) = build(fee)?;
            if wanted == fee {
                return Ok((outcome, numbers, fee));
            }
            before = fee;
            fee = wanted;
        }
        fee = fee.max(before);
        let (outcome, numbers, wanted) = build(fee)?;
        if fee < wanted {
            return Err(format!("the fee did not settle; {fee} is below the {wanted} asked"));
        }
        Ok((outcome, numbers, fee))
    }
}

/// The transaction as a chain-file entry (the same fields as `kcc20-launch-chain/1`, so the
/// sender's `build_transaction` reads it).
fn entry_json(tx: &Transaction, outcome: &Outcome, fee: u64, numbers: &Numbers) -> Value {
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
        "fee": fee,
        "fee_floor": numbers.fee_floor,
        "masses": {
            "compute_mass": numbers.compute_mass,
            "transient_mass": numbers.transient_mass,
            "calculated_storage_mass": numbers.storage_mass,
            "fee_mass": numbers.fee_mass,
        },
    })
}

/// The transaction a reader builds from the entry alone (as in `launch_real.rs`).
fn rebuilt_from_the_entry(entry: &Value) -> Transaction {
    let number = |value: &Value| value.as_u64().expect("a whole number");
    let bytes = |value: &Value| unhex(value.as_str().expect("hex text")).expect("hex");
    let hash =
        |value: &Value| Hash::from_bytes(<[u8; 32]>::try_from(bytes(value)).expect("32 bytes"));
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
                TransactionInput::new(
                    outpoint,
                    script,
                    sequence,
                    u8::try_from(number(&input["sig_op_count"])).expect("a count"),
                )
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
    let subnetwork =
        <[u8; 20]>::try_from(bytes(&entry["subnetwork_id"])).expect("a subnetwork id");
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

/// Checks the request, builds the payout twice (it must come out the same) and returns the
/// result document. Nothing is written.
fn build(harness: &Harness, request: &Request, issuer: u8) -> Result<Value, String> {
    let (expected, _) = gate_for(&request.network)
        .ok_or_else(|| format!("unknown network `{}`", request.network))?;
    let gate_network = harness.node.params.network_name();
    if gate_network != expected {
        return Err(format!("the node rules are those of `{gate_network}`, not `{expected}`"));
    }
    match request.recipient_scheme {
        OWNER_P2PK_SCHNORR if request.recipient.len() == 32 => {}
        OWNER_P2PKH_ECDSA if request.recipient.len() == 33 && matches!(request.recipient[0], 2 | 3) => {}
        _ => return Err("the recipient key does not fit its scheme".to_string()),
    }
    if request.feerate < MIN_FEERATE {
        return Err(format!("the fee rate {} is below {MIN_FEERATE}", request.feerate));
    }
    if request.coin_value == 0 {
        return Err("the coin value is 0".to_string());
    }
    if request.amount == 0 {
        return Err("the amount is 0".to_string());
    }
    if request.amount > request.reserve_amount {
        return Err(format!(
            "the amount {} is more than the reserve holds ({})",
            request.amount, request.reserve_amount
        ));
    }
    let issuer_key = keys::x_only(issuer);
    if request.recipient.as_slice() == issuer_key.as_slice() {
        return Err("the recipient is the issuer key itself".to_string());
    }
    let fee_cap = request.fee_cap.min(HARD_FEE_CAP);

    let payout = Payout { harness, issuer, request };
    let (outcome, numbers, fee) = payout.settle()?;
    if let Some(refusal) = refusal_of(&outcome) {
        return Err(refusal);
    }
    if fee < numbers.fee_floor {
        return Err(format!("the fee {fee} is below the mempool floor {}", numbers.fee_floor));
    }
    if fee > fee_cap {
        return Err(format!("the fee {fee} is above the cap {fee_cap}"));
    }
    assert_eq!(outcome.consensus.fee, Some(fee), "the fee a node sees");
    assert_eq!(outcome.mempool.fee, Some(fee), "the fee the mempool sees");

    let mut tx = outcome.committed_tx.clone();
    tx.set_storage_mass(numbers.storage_mass);
    tx.finalize();
    let id = tx.id();

    // What the transaction is, asserted output by output.
    let family = &*harness.family;
    let covenant = payout.covenant();
    let next = payout.next_states(Shape::default());
    assert_eq!(tx.inputs.len(), 2 + request.sweep.len(), "reserve, payer and swept coins");
    assert_eq!(tx.inputs[0].previous_outpoint, request.reserve.outpoint());
    assert_eq!(tx.inputs[1].previous_outpoint, request.payer.outpoint());
    for (i, coin) in request.sweep.iter().enumerate() {
        assert_eq!(tx.inputs[2 + i].previous_outpoint, coin.outpoint());
    }
    assert_eq!(tx.outputs.len(), 3, "three outputs");
    for (index, state) in next.iter().enumerate() {
        let output = &tx.outputs[index];
        assert_eq!(
            output.script_public_key,
            family
                .script_public_key(&State::from(state.clone()))
                .expect("an honest state"),
            "output {index} is locked to the claimed state"
        );
        assert_eq!(
            output.covenant.map(|b| (b.authorizing_input, b.covenant_id)),
            Some((0, covenant)),
            "output {index} is bound to input 0 under the covenant id"
        );
        assert_eq!(output.value, request.coin_value);
    }
    assert!(tx.outputs[2].covenant.is_none());
    assert_eq!(tx.outputs[2].script_public_key, payout.issuer_script());
    let total_in = request.reserve.value + request.payer.value + request.sweep.iter().map(|c| c.value).sum::<u64>();
    let total_out: u64 = tx.outputs.iter().map(|output| output.value).sum();
    assert_eq!(total_in - total_out, fee, "the fee is what the inputs hold above the outputs");
    assert!(tx.payload.is_empty() && tx.gas == 0 && tx.lock_time == 0);

    let entry = entry_json(&tx, &outcome, fee, &numbers);
    let rebuilt = rebuilt_from_the_entry(&entry);
    assert_eq!(rebuilt.id(), id, "the id of the transaction as the entry holds it");
    assert_eq!(rebuilt, tx, "the entry holds the transaction the gate judged");

    // Deterministic: a second build gives the same transaction, signatures included.
    let (again, _, again_fee) = payout.settle()?;
    let mut again_tx = again.committed_tx.clone();
    again_tx.set_storage_mass(numbers.storage_mass);
    again_tx.finalize();
    assert_eq!((again_tx.id(), again_fee), (id, fee), "two builds give the same payout");
    assert_eq!(again_tx, tx);

    let reserve_script = family
        .script_public_key(&State::from(payout.reserve_state()))
        .expect("the reserve state");
    let id_text = id.to_string();
    Ok(json!({
        "format": RESULT_FORMAT,
        "network": request.network,
        "burn_txid": request.burn_txid,
        "covenant_id": covenant.to_string(),
        "issuer": hex(&issuer_key),
        "recipient": hex(&request.recipient),
        "recipient_scheme": if request.recipient_scheme == OWNER_P2PKH_ECDSA { "ecdsa" } else { "schnorr" },
        "amount": request.amount,
        "fee": fee,
        "reserve_before": {
            "transaction_id": hex(&request.reserve.transaction_id),
            "index": request.reserve.index,
            "value": request.reserve.value,
            "amount": request.reserve_amount,
            "script_public_key_version": reserve_script.version(),
            "script_public_key": hex(reserve_script.script()),
        },
        "holder_coin": {
            "transaction_id": id_text,
            "index": 0,
            "value": request.coin_value,
            "amount": request.amount,
            "script_public_key_version": tx.outputs[0].script_public_key.version(),
            "script_public_key": hex(tx.outputs[0].script_public_key.script()),
        },
        "reserve_after": {
            "transaction_id": id_text,
            "index": 1,
            "value": request.coin_value,
            "amount": request.reserve_amount - request.amount,
            "script_public_key_version": tx.outputs[1].script_public_key.version(),
            "script_public_key": hex(tx.outputs[1].script_public_key.script()),
        },
        "payer_after": {
            "transaction_id": id_text,
            "index": 2,
            "value": tx.outputs[2].value,
            "script_public_key_version": tx.outputs[2].script_public_key.version(),
            "script_public_key": hex(tx.outputs[2].script_public_key.script()),
        },
        "transaction": entry,
    }))
}

fn write_new(path: &Path, text: &str) -> Result<(), String> {
    let mut options = fs::OpenOptions::new();
    options.write(true).create_new(true);
    let mut file = options
        .open(path)
        .map_err(|error| format!("{OUTPUT_ENV}: cannot create {} ({error})", path.display()))?;
    std::io::Write::write_all(&mut file, text.as_bytes())
        .map_err(|error| format!("{OUTPUT_ENV}: cannot write ({error})"))
}

fn real_run(input: &Path) -> Result<PathBuf, String> {
    let path_of = |variable: &str| -> Result<PathBuf, String> {
        match std::env::var_os(variable) {
            Some(value) if !value.is_empty() => Ok(PathBuf::from(value)),
            _ => Err(format!("{variable} is not set")),
        }
    };
    let output = path_of(OUTPUT_ENV)?;
    let key_path = path_of(KEY_ENV)?;
    let text = fs::read_to_string(input)
        .map_err(|error| format!("{INPUT_ENV}: the request cannot be read: {error}"))?;
    let request = parse_request(&text)?;
    let secret = load_key(&key_path)?;
    keys::register_key(ISSUER, secret);
    assert_eq!(keys::x_only(ISSUER), x_only_of(&secret));
    let (_, gate) = gate_for(&request.network).ok_or_else(|| format!("unknown network `{}`", request.network))?;
    let harness = Harness::pinned().with_node(gate);
    let result = build(&harness, &request, ISSUER)?;
    write_new(&output, &(serde_json::to_string_pretty(&result).expect("json") + "\n"))?;
    println!(
        "payout written to {}: {} tokens, fee {} sompi, transaction {}",
        output.display(),
        request.amount,
        result["fee"],
        result["transaction"]["transaction_id"].as_str().unwrap_or("?")
    );
    Ok(output)
}

// ---------------------------------------------------------------------------------------
// The self-test
// ---------------------------------------------------------------------------------------

fn made_up_key(label: &str) -> SecretKey {
    SecretKey::from_slice(blake3::hash(format!("dogk payout self-test key: {label}").as_bytes()).as_bytes())
        .expect("a valid made-up key")
}

/// The full supply of DOGK in its smallest unit, as the 21 November run created it.
const SUPPLY: i64 = 227_000_000_000_000_000;

fn made_up_request(feerate: u64) -> Request {
    Request {
        network: NETWORK.to_string(),
        burn_txid: hex(blake3::hash(b"dogk payout self-test burn 1").as_bytes()),
        feerate,
        fee_cap: HARD_FEE_CAP,
        coin_value: SOMPI_PER_KAS / 2,
        covenant_id: *blake3::hash(b"dogk payout self-test covenant").as_bytes(),
        reserve: CoinRef {
            transaction_id: *blake3::hash(b"dogk payout self-test reserve").as_bytes(),
            index: 0,
            value: SOMPI_PER_KAS / 2,
        },
        reserve_amount: SUPPLY,
        payer: CoinRef {
            transaction_id: *blake3::hash(b"dogk payout self-test payer").as_bytes(),
            index: 2,
            value: 10 * SOMPI_PER_KAS,
        },
        sweep: Vec::new(),
        recipient: keys::x_only(TEST_HOLDER).to_vec(),
        recipient_scheme: OWNER_P2PK_SCHNORR,
        amount: 1_234_500_000_000,
    }
}

/// A forbidden move must be refused by the scripts at input 0 (the reserve coin).
fn refused_at_reserve(harness: &Harness, payout: &Payout<'_>, shape: Shape, fee: u64, what: &str) {
    let scenario = payout.scenario(shape, fee).expect("the payer covers it");
    let outcome = harness.run(&scenario);
    assert!(!outcome.scripts_accept(), "{what}: the scripts must refuse it");
    assert!(
        outcome.scripts.refused_inputs.contains(&0),
        "{what}: the reserve input is the one refused, got {:?}",
        outcome.scripts.refused_inputs
    );
    println!("  {what}: refused at inputs {:?}", outcome.scripts.refused_inputs);
}

fn self_test_at(harness: &Harness, feerate: u64) {
    println!("self-test, fee rate {feerate}");
    let first = made_up_request(feerate);
    let result = build(harness, &first, TEST_ISSUER)
        .unwrap_or_else(|error| panic!("first payout at fee rate {feerate}: {error}"));
    let fee = result["fee"].as_u64().expect("a fee");
    assert!(fee <= first.fee_cap);
    assert_eq!(result["reserve_after"]["amount"], SUPPLY - first.amount);
    println!("  payout 1: fee {fee} sompi, transaction {}", result["transaction"]["transaction_id"]);

    // The second payout spends the reserve and the change the first one created.
    let coin = |doc: &Value| CoinRef {
        transaction_id: hex32(doc["transaction_id"].as_str().expect("id"), "id").expect("id"),
        index: u32::try_from(doc["index"].as_u64().expect("index")).expect("index"),
        value: doc["value"].as_u64().expect("value"),
    };
    let second = Request {
        burn_txid: hex(blake3::hash(b"dogk payout self-test burn 2").as_bytes()),
        reserve: coin(&result["reserve_after"]),
        reserve_amount: result["reserve_after"]["amount"].as_i64().expect("amount"),
        payer: coin(&result["payer_after"]),
        amount: 1,
        ..first.clone()
    };
    let result2 = build(harness, &second, TEST_ISSUER)
        .unwrap_or_else(|error| panic!("second payout at fee rate {feerate}: {error}"));
    assert_eq!(result2["reserve_after"]["amount"], SUPPLY - first.amount - 1);
    println!("  payout 2: fee {} sompi, transaction {}", result2["fee"], result2["transaction"]["transaction_id"]);

    // Forbidden moves, built at the honest fee.
    let payout = Payout { harness, issuer: TEST_ISSUER, request: &first };
    refused_at_reserve(harness, &payout, Shape { signer: Some(TEST_HOLDER), inflate: false }, fee,
        "signed by another key than the reserve's owner");
    refused_at_reserve(harness, &payout, Shape { signer: None, inflate: true }, fee,
        "more tokens out than the reserve holds");

    // Requests the builder refuses before it builds anything.
    let too_much = Request { amount: SUPPLY + 1, ..first.clone() };
    assert!(build(harness, &too_much, TEST_ISSUER).is_err());
    let to_self = Request { recipient: keys::x_only(TEST_ISSUER).to_vec(), ..first.clone() };
    // A holder with an ECDSA address: the coin is owned by BLAKE3 of the compressed key.
    let ecdsa = Request {
        recipient: keys::compressed(TEST_HOLDER).to_vec(),
        recipient_scheme: OWNER_P2PKH_ECDSA,
        ..first.clone()
    };
    let paid = build(harness, &ecdsa, TEST_ISSUER).unwrap_or_else(|error| panic!("ECDSA payout: {error}"));
    assert_eq!(paid["recipient_scheme"], "ecdsa");
    println!("  payout to an ECDSA holder: fee {} sompi", paid["fee"]);
    // Ten holders' 0.5 KAS deposits swept into one payout, with a payer coin too small alone.
    let deposits: Vec<CoinRef> = (0..10u8)
        .map(|i| CoinRef {
            transaction_id: *blake3::hash(&[b'd', i]).as_bytes(),
            index: 0,
            value: SOMPI_PER_KAS / 2,
        })
        .collect();
    let swept = Request {
        payer: CoinRef { value: SOMPI_PER_KAS / 2, ..first.payer.clone() },
        sweep: deposits,
        ..first.clone()
    };
    let paid = build(harness, &swept, TEST_ISSUER).unwrap_or_else(|error| panic!("sweeping payout: {error}"));
    assert_eq!(paid["transaction"]["inputs"].as_array().map(Vec::len), Some(12));
    println!("  payout sweeping 10 deposits: fee {} sompi, change {}", paid["fee"], paid["payer_after"]["value"]);
    let bad_key = Request { recipient: vec![9; 33], ..ecdsa.clone() };
    assert!(build(harness, &bad_key, TEST_ISSUER).is_err());
    assert!(build(harness, &to_self, TEST_ISSUER).is_err());
    let mainnet = Request { network: "mainnet".to_string(), ..first.clone() };
    assert!(build(harness, &mainnet, TEST_ISSUER).is_err());
    // A cap below the fee the rule asks is refused, not paid.
    let capped = Request { fee_cap: fee - 1, ..first.clone() };
    let refused = build(harness, &capped, TEST_ISSUER).expect_err("a fee above the cap");
    assert!(refused.contains("above the cap"), "{refused}");
    let poor = Request {
        payer: CoinRef { value: 1_000, ..first.payer.clone() },
        ..first.clone()
    };
    assert!(build(harness, &poor, TEST_ISSUER).is_err());

    // No secret key anywhere in the result.
    let text = serde_json::to_string(&result).expect("json");
    for label in ["issuer", "holder"] {
        assert!(!text.contains(&hex(&made_up_key(label).secret_bytes())));
    }
}

fn self_test() {
    keys::register_key(TEST_ISSUER, made_up_key("issuer"));
    keys::register_key(TEST_HOLDER, made_up_key("holder"));
    let harness = Harness::pinned();
    self_test_at(&harness, 100);
    self_test_at(&harness, 955);
    // The same payout judged by mainnet rules, at a mainnet fee rate.
    let mainnet = Harness::pinned().with_node(GateParams::mainnet());
    let request = Request { network: "mainnet".to_string(), feerate: 100, ..made_up_request(100) };
    let result = build(&mainnet, &request, TEST_ISSUER).unwrap_or_else(|error| panic!("mainnet payout: {error}"));
    println!("  mainnet payout at fee rate 100: fee {} sompi", result["fee"]);
    let wrong = Request { network: "testnet-10".to_string(), ..request };
    assert!(build(&mainnet, &wrong, TEST_ISSUER).is_err(), "testnet request on mainnet rules");
}

#[test]
fn a_payout_is_built_and_judged_by_the_node_rules() {
    if !checks::mutation::mode().is_plain() {
        return;
    }
    match std::env::var_os(INPUT_ENV).filter(|value| !value.is_empty()) {
        Some(input) => {
            if let Err(error) = real_run(Path::new(&input)) {
                panic!("no payout was written: {error}");
            }
        }
        None => self_test(),
    }
}

#[test]
fn a_request_is_read_as_the_format_describes_it() {
    let id = "11".repeat(32);
    let text = json!({
        "format": REQUEST_FORMAT,
        "network": NETWORK,
        "burn_txid": "22".repeat(32),
        "feerate": 100,
        "fee_cap": 50_000_000u64,
        "coin_value": 50_000_000u64,
        "covenant_id": "33".repeat(32),
        "reserve": {"transaction_id": id, "index": 1, "value": 50_000_000u64, "amount": SUPPLY},
        "payer": {"transaction_id": id, "index": 2, "value": 900_000_000u64},
        "recipient": "44".repeat(32),
        "amount": 5
    })
    .to_string();
    let request = parse_request(&text).expect("a good request");
    assert_eq!(request.reserve_amount, SUPPLY);
    assert_eq!(request.payer.index, 2);
    assert_eq!(request.amount, 5);
    assert!(parse_request(&text.replace(REQUEST_FORMAT, "other/1")).is_err());
    assert!(parse_request(&text.replace("\"amount\":5", "\"amount\":-5")).is_err());
}
