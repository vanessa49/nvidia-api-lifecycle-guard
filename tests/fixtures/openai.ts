import OpenAI from "openai";
new OpenAI({ baseURL: "https://integrate.api.nvidia.com/v1", apiKey: process.env.NVIDIA_API_KEY }).chat.completions.create({ model: "acme/openai-chat", messages: [] });
