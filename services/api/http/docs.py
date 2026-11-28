"""Self-contained Swagger UI page for the versioned API."""


def swagger_html() -> str:
    return """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">
<title>KOOORA PRO API — Swagger</title>
<link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css">
</head>
<body>
<div id="swagger-ui"></div>
<script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js" crossorigin></script>
<script>
window.addEventListener('DOMContentLoaded',function(){
  if(!window.SwaggerUIBundle){document.getElementById('swagger-ui').textContent=
    'Swagger UI assets could not be loaded; the raw specification is available at /api/v1/openapi.json.';return;}
  SwaggerUIBundle({url:'/api/v1/openapi.json',dom_id:'#swagger-ui',deepLinking:true,
    persistAuthorization:true,defaultModelsExpandDepth:2});
});
</script>
</body>
</html>
"""
