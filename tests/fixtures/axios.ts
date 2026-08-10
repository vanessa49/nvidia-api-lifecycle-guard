import axios from "axios";
axios.post("https://integrate.api.nvidia.com/v1/completions", { model: "acme/axios-chat" }, { timeout: 5000 });
