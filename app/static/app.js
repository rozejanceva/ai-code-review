const output = document.querySelector("#output");
const webhookUrl = document.querySelector("#webhookUrl");
const githubStatus = document.querySelector("#githubStatus");
const openGithub = document.querySelector("#openGithub");
let githubUrl = "https://github.com";

webhookUrl.textContent = `${window.location.origin}/api/github/webhook`;
loadGithubStatus();

document.querySelectorAll(".mode").forEach((button) => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".mode").forEach((item) => item.classList.remove("is-active"));
    document.querySelectorAll(".panel").forEach((item) => item.classList.remove("is-active"));
    button.classList.add("is-active");
    document.querySelector(`#${button.dataset.panel}`).classList.add("is-active");
    if (button.dataset.panel === "prPanel") {
      window.open(githubUrl, "_blank", "noopener,noreferrer");
    }
  });
});

openGithub.addEventListener("click", () => {
  window.open(githubUrl, "_blank", "noopener,noreferrer");
});

document.querySelector("#clearOutput").addEventListener("click", () => {
  output.textContent = "Choose a review mode to begin.";
  output.classList.remove("error");
});

document.querySelector("#pasteForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  setLoading("Reviewing pasted code...");
  const form = new FormData(event.currentTarget);
  const payload = {
    code: form.get("code"),
  };

  await sendReview("/api/reviews/paste", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
});

document.querySelector("#uploadForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  setLoading("Uploading and reviewing file...");
  const form = new FormData(event.currentTarget);
  await sendReview("/api/reviews/upload", {
    method: "POST",
    body: form,
  });
});

async function sendReview(url, options) {
  try {
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.detail || "Review failed.");
    }
    output.classList.remove("error");
    output.textContent = data.review || JSON.stringify(data, null, 2);
  } catch (error) {
    output.classList.add("error");
    output.textContent = error.message;
  }
}

function setLoading(message) {
  output.classList.remove("error");
  output.textContent = message;
}

async function loadGithubStatus() {
  try {
    const response = await fetch("/api/github/status");
    const status = await response.json();
    githubUrl = status.github_url || githubUrl;
    if (status.configured) {
      githubStatus.textContent = "GitHub webhook is ready.";
      githubStatus.classList.add("is-ready");
    } else {
      githubStatus.textContent = "GitHub setup needs GITHUB_TOKEN and GITHUB_WEBHOOK_SECRET in .env.";
      githubStatus.classList.remove("is-ready");
    }
  } catch {
    githubStatus.textContent = "Could not check GitHub setup.";
  }
}
