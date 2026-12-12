/** @type {import('next').NextConfig} */
import { fileURLToPath } from "node:url";
import path from "node:path";
const nextConfig = {
  output: "standalone",
  turbopack: { root: path.dirname(fileURLToPath(import.meta.url)) },
  serverExternalPackages: ["bcryptjs", "ws"],
  async headers() {
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Frame-Options", value: "DENY" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          {
            key: "Content-Security-Policy",
            value: [
              "default-src 'self'",
              "script-src 'self' 'unsafe-inline' 'unsafe-eval'",
              "style-src 'self' 'unsafe-inline'",
              "img-src 'self' data:",
              "connect-src 'self'",
              "font-src 'self'",
              // Analytics embeds: env-configured dashboard origins plus local defaults.
              "frame-src 'self' http://localhost:4001 http://127.0.0.1:4001 http://127.0.0.1:14001 http://localhost:20128 http://127.0.0.1:20128",
            ].join("; "),
          },
        ],
      },
    ];
  },
};

export default nextConfig;
