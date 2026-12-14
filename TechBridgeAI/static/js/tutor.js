document.addEventListener("DOMContentLoaded", () => {
 const input = document.getElementById("tutorInput");
 const send = document.getElementById("sendTutor");
 const box = document.getElementById("chatMessages");
 function addMessage(text, cls) {
   const div = document.createElement("div");
   div.className = "message " + cls;
   div.textContent = text;
   box.appendChild(div);
   box.scrollTop = box.scrollHeight;
 }
 async function submit() {
   const message = input.value.trim();
   if (!message) return;
   addMessage(message, "user-message");
   input.value = "";
   send.disabled = true;
   const wait = document.createElement("div");
   wait.className = "message ai-message";
   wait.textContent = "Thinking...";
   box.appendChild(wait);
   try {
     const response = await fetch("/api/tutor", {
       method: "POST", headers: {"Content-Type":"application/json"},
       body: JSON.stringify({message})
     });
     const data = await response.json();
     wait.textContent = data.answer || data.error || "No response received.";
   } catch (e) {
     wait.textContent = "Could not connect to the AI service. Please try again.";
   } finally {
     send.disabled = false;
     box.scrollTop = box.scrollHeight;
     input.focus();
   }
 }
 send.addEventListener("click", submit);
 input.addEventListener("keydown", e => {
   if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(); }
 });
});
