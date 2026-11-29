import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static export: every page is prerendered from committed JSON; there is no server.
  output: "export",
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
