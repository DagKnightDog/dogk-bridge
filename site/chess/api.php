<?php
// DagKnight Dog Chess - online game relay.
// Stores each game as a small JSON file outside the web root. Both players' pages
// check every move with the same rules engine, so a bad move is rejected on screen.
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');

$DIR = dirname(__DIR__, 2) . '/chess-games';
if (!is_dir($DIR) && !@mkdir($DIR, 0700, true)) {
    $DIR = __DIR__ . '/data';
    if (!is_dir($DIR)) { @mkdir($DIR, 0700, true); @file_put_contents($DIR . '/.htaccess', "Require all denied\nDeny from all\n"); }
}
const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';

function out($a, $code = 200) { http_response_code($code); echo json_encode($a); exit; }
function rnd($n) { return substr(bin2hex(random_bytes(16)), 0, $n); }
function path($id) { global $DIR; return $DIR . '/' . $id . '.json'; }
function valid_id($id) { return is_string($id) && preg_match('/^[a-z0-9]{8}$/', $id); }

$in = $_SERVER['REQUEST_METHOD'] === 'POST' ? (json_decode(file_get_contents('php://input'), true) ?: []) : $_GET;
$action = $in['action'] ?? '';

// open + lock a game file; returns [handle, game]
function open_game($id) {
    if (!valid_id($id) || !is_file(path($id))) out(['error' => 'Game not found. It may have expired.'], 404);
    $h = fopen(path($id), 'r+');
    flock($h, LOCK_EX);
    $g = json_decode(stream_get_contents($h), true);
    return [$h, $g];
}
function save_game($h, $g) {
    ftruncate($h, 0); rewind($h);
    fwrite($h, json_encode($g));
    fflush($h); flock($h, LOCK_UN); fclose($h);
}
function seat($g, $token) {
    if (!$token) return null;
    if (hash_equals($g['tokens']['w'] ?? '', $token)) return 'w';
    if (hash_equals($g['tokens']['b'] ?? '', $token)) return 'b';
    return null;
}
function view($g, $me = null) {
    $now = time();
    return [
        'id' => $g['id'], 'ver' => $g['ver'], 'moves' => $g['moves'], 'start' => $g['start'],
        'result' => $g['result'], 'reason' => $g['reason'],
        'joined' => ['w' => !empty($g['tokens']['w']), 'b' => !empty($g['tokens']['b'])],
        'online' => ['w' => ($now - ($g['seen']['w'] ?? 0)) < 20, 'b' => ($now - ($g['seen']['b'] ?? 0)) < 20],
        'rematch' => $g['rematch'], 'next' => $g['next'] ?? null, 'me' => $me,
    ];
}

if ($action === 'create') {
    // tidy up games older than 14 days
    foreach (glob($GLOBALS['DIR'] . '/*.json') ?: [] as $f) if (filemtime($f) < time() - 14 * 86400) @unlink($f);
    $color = in_array($in['color'] ?? '', ['w', 'b'], true) ? $in['color'] : (random_int(0, 1) ? 'w' : 'b');
    do { $id = rnd(8); } while (is_file(path($id)));
    $token = rnd(24);
    $g = ['id' => $id, 'ver' => 1, 'start' => START, 'moves' => [], 'result' => null, 'reason' => null,
          'tokens' => ['w' => null, 'b' => null], 'seen' => ['w' => 0, 'b' => 0], 'rematch' => ['w' => false, 'b' => false], 'created' => time()];
    $g['tokens'][$color] = $token;
    $g['seen'][$color] = time();
    file_put_contents(path($id), json_encode($g), LOCK_EX);
    out(['id' => $id, 'token' => $token, 'color' => $color, 'state' => view($g, $color)]);
}

if ($action === 'join') {
    [$h, $g] = open_game($in['id'] ?? '');
    $me = seat($g, $in['token'] ?? '');
    $token = $in['token'] ?? '';
    if (!$me) {
        foreach (['w', 'b'] as $c) if (empty($g['tokens'][$c])) { $token = rnd(24); $g['tokens'][$c] = $token; $me = $c; $g['ver']++; break; }
    }
    if ($me) $g['seen'][$me] = time();
    save_game($h, $g);
    out(['token' => $me ? $token : null, 'color' => $me, 'state' => view($g, $me)]);
}

if ($action === 'state') {
    $id = $in['id'] ?? '';
    if (!valid_id($id) || !is_file(path($id))) out(['error' => 'Game not found. It may have expired.'], 404);
    $g = json_decode(file_get_contents(path($id)), true);
    $me = seat($g, $in['token'] ?? '');
    if ($me && time() - ($g['seen'][$me] ?? 0) >= 5) {
        [$h, $g] = open_game($id);
        $g['seen'][$me] = time();
        save_game($h, $g);
    }
    if (isset($in['since']) && (int)$in['since'] === $g['ver']) out(['same' => true, 'ver' => $g['ver'], 'online' => view($g)['online']]);
    out(['state' => view($g, $me)]);
}

if ($action === 'move') {
    [$h, $g] = open_game($in['id'] ?? '');
    $me = seat($g, $in['token'] ?? '');
    $mv = $in['move'] ?? [];
    $turn = count($g['moves']) % 2 === 0 ? 'w' : 'b';
    $err = null;
    if (!$me) $err = 'You are watching this game, not playing.';
    elseif ($g['result']) $err = 'This game is over.';
    elseif ((int)($in['ver'] ?? 0) !== $g['ver']) $err = 'stale';
    elseif ($me !== $turn) $err = 'Not your turn.';
    elseif (!preg_match('/^[a-h][1-8]$/', $mv['from'] ?? '') || !preg_match('/^[a-h][1-8]$/', $mv['to'] ?? '')) $err = 'Bad move.';
    if ($err) { flock($h, LOCK_UN); fclose($h); out(['error' => $err, 'state' => view($g, $me)], 409); }
    $promo = in_array($mv['promotion'] ?? '', ['Q', 'R', 'B', 'N'], true) ? $mv['promotion'] : null;
    $g['moves'][] = ['from' => $mv['from'], 'to' => $mv['to'], 'promotion' => $promo];
    $g['ver']++;
    $g['seen'][$me] = time();
    if (in_array($in['result'] ?? '', ['w', 'b', 'draw'], true)) { $g['result'] = $in['result']; $g['reason'] = substr(preg_replace('/[^a-z]/', '', $in['reason'] ?? ''), 0, 20); }
    save_game($h, $g);
    out(['state' => view($g, $me)]);
}

if ($action === 'resign') {
    [$h, $g] = open_game($in['id'] ?? '');
    $me = seat($g, $in['token'] ?? '');
    if ($me && !$g['result']) { $g['result'] = $me === 'w' ? 'b' : 'w'; $g['reason'] = 'resign'; $g['ver']++; }
    save_game($h, $g);
    out(['state' => view($g, $me)]);
}

if ($action === 'rematch') {
    [$h, $g] = open_game($in['id'] ?? '');
    $me = seat($g, $in['token'] ?? '');
    if ($me && $g['result'] && empty($g['next'])) {
        $g['rematch'][$me] = true;
        $g['ver']++;
        if ($g['rematch']['w'] && $g['rematch']['b']) {
            // new game with colours swapped; each player keeps their own token
            do { $nid = rnd(8); } while (is_file(path($nid)));
            $n = ['id' => $nid, 'ver' => 1, 'start' => START, 'moves' => [], 'result' => null, 'reason' => null,
                  'tokens' => ['w' => $g['tokens']['b'], 'b' => $g['tokens']['w']], 'seen' => ['w' => time(), 'b' => time()],
                  'rematch' => ['w' => false, 'b' => false], 'created' => time()];
            file_put_contents(path($nid), json_encode($n), LOCK_EX);
            $g['next'] = $nid;
        }
    }
    save_game($h, $g);
    out(['state' => view($g, $me)]);
}

out(['error' => 'Unknown action.'], 400);
