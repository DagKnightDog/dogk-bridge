<?php
// One-time setup: registers the webhook and the command menu. Visit /tgbot/setup.php?key=SETUP_KEY
$cfg = @include '/home2/dagknigh/dogk-bot/config.php';
header('Content-Type: text/plain; charset=utf-8');
if (!is_array($cfg) || empty($cfg['setup_key']) || !hash_equals($cfg['setup_key'], (string)($_GET['key'] ?? ''))) { http_response_code(403); exit("Forbidden\n"); }
if (empty($cfg['bot_token'])) exit("No bot token in config yet.\n");
function call($m, $p) { global $cfg; $ch = curl_init("https://api.telegram.org/bot{$cfg['bot_token']}/$m"); curl_setopt_array($ch, [CURLOPT_POST => 1, CURLOPT_RETURNTRANSFER => 1, CURLOPT_HTTPHEADER => ['Content-Type: application/json'], CURLOPT_POSTFIELDS => json_encode($p)]); $r = json_decode(curl_exec($ch), true); curl_close($ch); return $r; }
$me = call('getMe', []);
echo "Bot: @" . ($me['result']['username'] ?? '?') . "\n";
$w = call('setWebhook', ['url' => 'https://dagknightdog.com/tgbot/hook.php', 'secret_token' => $cfg['webhook_secret'], 'allowed_updates' => ['message'], 'drop_pending_updates' => true]);
echo "Webhook: " . (!empty($w['ok']) ? 'set' : 'FAILED ' . ($w['description'] ?? '')) . "\n";
$cmds = [['command' => 'swap', 'description' => 'How to swap KRC-20 → KCC-20'], ['command' => 'token', 'description' => 'Official KCC-20 token ID'], ['command' => 'deadline', 'description' => 'When the swap closes'], ['command' => 'nft', 'description' => 'DOGK NFT airdrop'], ['command' => 'links', 'description' => 'Official links'], ['command' => 'safety', 'description' => 'Stay safe from scams'], ['command' => 'help', 'description' => 'What I can do']];
$zh = [['command' => 'swap', 'description' => '如何兑换 KRC-20 → KCC-20'], ['command' => 'token', 'description' => '官方 KCC-20 代币 ID'], ['command' => 'deadline', 'description' => '兑换截止时间'], ['command' => 'nft', 'description' => 'DOGK NFT 空投'], ['command' => 'links', 'description' => '官方链接'], ['command' => 'safety', 'description' => '防骗提示'], ['command' => 'help', 'description' => '帮助']];
echo "Commands: " . (!empty(call('setMyCommands', ['commands' => $cmds])['ok']) ? 'set' : 'failed') . "\n";
call('setMyCommands', ['commands' => $zh, 'language_code' => 'zh']);
call('setMyDescription', ['description' => "Official DagKnight Dog helper. Ask about the KRC-20 → KCC-20 swap, the official token ID, the DOGK NFT airdrop and links. Admins never DM first."]);
$i = call('getWebhookInfo', []);
echo "Pending: " . ($i['result']['pending_update_count'] ?? '?') . ", last error: " . ($i['result']['last_error_message'] ?? 'none') . "\n";
