<?php

declare(strict_types=1);

header('Content-Type: application/json');
header('Cache-Control: no-store');

if ($_SERVER['REQUEST_METHOD'] !== 'GET') {
    http_response_code(405);
    header('Allow: GET');
    echo json_encode(['detail' => 'Method not allowed']);
    exit;
} 

if ($_SERVER["REQUEST_URI"] !== '/health') {
    http_response_code(404);
    echo json_encode(['detail' => 'Not found']);
    exit;
}

echo json_encode([
    'fixture_id' => 'prohori-php-health',
    'php_version' => PHP_VERSION,
    'sapi' => PHP_SAPI,
    'architecture' => php_uname('m'),
], JSON_THROW_ON_ERROR);