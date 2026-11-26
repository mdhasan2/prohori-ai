<?php

declare(strict_types=1);

header('Content-Type: application/json');
header('Cache-Control: no-store');

if ($_SERVER['REQUEST_METHOD'] !== 'GET' || $_SERVER['REQUEST_URI'] !== '/index.php') {
    http_response_code(404);
    echo json_encode(['detail' => 'Not found']);
    exit;
}

$osRelease = parse_ini_file('/etc/os-release');
$modules = apache_get_modules();

$preforkLoaded =
    in_array('mod_mpm_prefork', $modules, true)
    || in_array('mpm_prefork', $modules, true)
    || is_file('/etc/apache2/mods-enabled/mpm_prefork.load');

echo json_encode([
    'fixture_id' => 'prohori-php-bookworm',
    'php_version' => PHP_VERSION,
    'sapi' => PHP_SAPI,
    'architecture' => php_uname('m'),
    'distribution_id' => $osRelease['ID'] ?? null,
    'distribution_version' => $osRelease['VERSION_ID'] ?? null,
    'apache_version' => apache_get_version(),
    'prefork_loaded' => $preforkLoaded,
    'memory_limit' => ini_get('memory_limit'),
    'max_input_vars' => ini_get('max_input_vars'),
    'session_upload_progress_enabled' =>
        ini_get('session.upload_progress.enabled') === '1',
], JSON_THROW_ON_ERROR);