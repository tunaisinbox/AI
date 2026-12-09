export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // プリフライト（CORS）対応
    if (request.method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: corsHeaders(),
      });
    }

    // ヘルスチェック用（GET /health）
    if (url.pathname === "/health" && request.method === "GET") {
      return new Response(
        JSON.stringify({
          status: "ok",
          hasColabUrl: Boolean(env.COLAB_API_URL),
        }),
        {
          status: 200,
          headers: { "Content-Type": "application/json", ...corsHeaders() },
        }
      );
    }

    // チャット中継（POST /chat）
    if (url.pathname !== "/chat" || request.method !== "POST") {
      return new Response(JSON.stringify({ error: "Not found" }), {
        status: 404,
        headers: { "Content-Type": "application/json", ...corsHeaders() },
      });
    }

    if (!env.COLAB_API_URL) {
      return new Response(JSON.stringify({ error: "COLAB_API_URL is not set" }), {
        status: 500,
        headers: { "Content-Type": "application/json", ...corsHeaders() },
      });
    }

    try {
      const targetUrl = env.COLAB_API_URL.replace(/\/+$/, "") + "/chat";
      const bodyText = await request.text();

      const headers = {
        "Content-Type": "application/json",
        "ngrok-skip-browser-warning": "1",
      };
      if (env.AI_SHARED_KEY) {
        headers["X-AI-Key"] = env.AI_SHARED_KEY;
      }

      const upstream = await fetch(targetUrl, {
        method: "POST",
        headers,
        body: bodyText,
      });

      const respText = await upstream.text();
      return new Response(respText, {
        status: upstream.status,
        headers: {
          "Content-Type": upstream.headers.get("content-type") || "application/json",
          ...corsHeaders(),
        },
      });
    } catch (err) {
      return new Response(JSON.stringify({ error: "Upstream error: " + err.message }), {
        status: 502,
        headers: { "Content-Type": "application/json", ...corsHeaders() },
      });
    }
  },
};

function corsHeaders() {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type, ngrok-skip-browser-warning, X-AI-Key",
  };
}
