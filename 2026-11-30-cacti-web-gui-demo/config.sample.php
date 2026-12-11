<?php
/*
 * Redacted sample Cacti database configuration (include/config.php).
 * Official reference: https://docs.cacti.net/Installing-Under-Ubuntu-Debian.md
 * Never commit real passwords. Store generated lab passwords in a mode-600
 * file excluded by .gitignore (for example /root/.cacti-lab.secret).
 */

$database_type     = 'mysql';
$database_default  = 'cacti';
$database_hostname = 'localhost';
$database_username = 'cactiuser';
$database_password = 'REPLACE_WITH_GENERATED_LAB_PASSWORD';
$database_port     = '3306';
$database_retries  = 5;
$database_ssl      = false;

$url_path = '/cacti/';
$cacti_session_name = 'Cacti';
