export async function ask() { return fetch("https://integrate.api.nvidia.com/v1/chat/completions", { body: JSON.stringify({ model: "acme/fetch-chat", stream: true }) }); }
