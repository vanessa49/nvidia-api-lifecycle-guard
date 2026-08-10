export default { plugins: [{ name: "proxy", configureServer() { /* /api/nvidia -> https://integrate.api.nvidia.com/v1; NVIDIA_API_KEY injected */ } }] };
