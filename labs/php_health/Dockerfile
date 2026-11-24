FROM php:8.4-cli-bookworm

WORKDIR /app

COPY router.php /app/router.php

USER 65534:65534

EXPOSE 8080

CMD ["php", "-d", "expose_php=0", "-d", "display_errors=0", "-S", "0.0.0.0:8080", "/app/router.php"]