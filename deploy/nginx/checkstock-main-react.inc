location = /api/auth/login {
    limit_req zone=checkstock_react_login burst=10 nodelay;
    limit_req_status 429;
    error_page 429 = @checkstock_login_rate_limited;
    client_max_body_size 16k;
    proxy_cache off;
    proxy_intercept_errors off;
    proxy_hide_header Cache-Control;
    add_header Cache-Control "no-store" always;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:8000;
}

location @checkstock_login_rate_limited {
    default_type application/json;
    add_header Cache-Control "no-store" always;
    add_header Vary Origin always;
    add_header Access-Control-Allow-Origin $checkstock_login_cors_origin always;
    add_header Access-Control-Allow-Credentials $checkstock_login_cors_credentials always;
    return 429 '{"detail":"rate_limited"}';
}

location ^~ /api/auth/ {
    proxy_cache off;
    proxy_intercept_errors off;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:8000;
}

location ^~ /static/checkstock-ui/api/ {
    proxy_cache off;
    proxy_intercept_errors off;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:8000;
}
