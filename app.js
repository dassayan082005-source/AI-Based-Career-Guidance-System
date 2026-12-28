const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

// Login and registration
const authTabs = document.querySelectorAll('.auth-tab');
if (authTabs.length) {
    const loginForm = document.getElementById('login-form');
    const registerForm = document.getElementById('register-form');
    const errorBox = document.getElementById('auth-error');
    const showMode = mode => {
        loginForm.classList.toggle('hidden', mode !== 'login');
        registerForm.classList.toggle('hidden', mode !== 'register');
        authTabs.forEach(tab => tab.classList.toggle('active', tab.dataset.mode === mode));
        errorBox.classList.add('hidden');
        history.replaceState(null, '', `/auth?mode=${mode}`);
    };
    authTabs.forEach(tab => tab.addEventListener('click', () => showMode(tab.dataset.mode)));
    async function submitAuth(form, endpoint) {
        errorBox.classList.add('hidden');
        const button = form.querySelector('button[type="submit"]');
        button.disabled = true;
        try {
            const body = Object.fromEntries(new FormData(form).entries());
            const response = await fetch(endpoint, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
            const result = await response.json();
            if (!response.ok || !result.success) throw new Error(result.error || 'Please try again.');
            location.assign(result.redirect || '/dashboard');
        } catch (error) {
            errorBox.textContent = error.message;
            errorBox.classList.remove('hidden');
        } finally { button.disabled = false; }
    }
    loginForm.addEventListener('submit', event => {event.preventDefault();submitAuth(loginForm,'/api/auth/login');});
    registerForm.addEventListener('submit', event => {event.preventDefault();submitAuth(registerForm,'/api/auth/register');});
}

// Assessment form: calls the existing career recommendation API.
const careerForm = document.getElementById('careerForm');
if (careerForm) {
    const feedback = document.getElementById('interest-feedback');
    const errorBox = document.getElementById('assessment-error');
    document.querySelectorAll('input[name="interest"]').forEach(input => input.addEventListener('change', () => {
        const chosen = document.querySelectorAll('input[name="interest"]:checked');
        if (chosen.length > 3) {
            input.checked = false;
            feedback.textContent = 'Choose up to 3 areas.';
            feedback.classList.add('interest-error');
        } else {
            feedback.textContent = chosen.length ? `${chosen.length} of 3 selected.` : 'Select at least one area.';
            feedback.classList.remove('interest-error');
        }
    }));
    careerForm.addEventListener('submit', async event => {
        event.preventDefault();
        errorBox.classList.add('hidden');
        const interests = Array.from(document.querySelectorAll('input[name="interest"]:checked')).map(item => item.value);
        if (!interests.length) {
            feedback.textContent = 'Select at least one area to continue.';
            feedback.classList.add('interest-error');
            return;
        }
        const payload = {
            name: '',
            marks: Number(document.getElementById('marks').value),
            age: Number(document.getElementById('age').value),
            interests,
            skills: document.getElementById('skills').value.trim()
        };
        document.getElementById('loading-overlay').classList.remove('hidden');
        const button = careerForm.querySelector('button[type="submit"]'); button.disabled = true;
        try {
            const response = await fetch('/api/career-report', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
            const data = await response.json();
            if (!response.ok || !data.success) throw new Error(data.error || 'Could not create the report. Please try again.');
            location.assign(`/results/${data.report_id}`);
        } catch (error) {
            errorBox.textContent = error.message;
            errorBox.classList.remove('hidden');
            document.getElementById('loading-overlay').classList.add('hidden');
            button.disabled = false;
        }
    });
}

// Career report, comparison view, and PDF
async function downloadReport(report) {
    try {
        const response = await fetch('/api/generate-pdf', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:report.name,careers:report.topCareers,tips:report.tips})});
        if (!response.ok) {const err=await response.json().catch(()=>({})); throw new Error(err.error || 'PDF could not be created.');}
        const url = URL.createObjectURL(await response.blob());
        const anchor = document.createElement('a');
        anchor.href = url;
        anchor.download = `Career_Report_${String(report.name||'Student').replace(/[^a-z0-9_-]+/gi,'_')}.pdf`;
        document.body.appendChild(anchor); anchor.click(); anchor.remove(); URL.revokeObjectURL(url);
    } catch (error) { alert(error.message); }
}

// Dashboard report download buttons.
document.querySelectorAll('[data-download]').forEach(button => button.addEventListener('click', async () => {
    button.disabled = true;
    try {
        const response = await fetch(`/api/reports/${button.dataset.download}`);
        const report = await response.json();
        if (!response.ok) throw new Error(report.error || 'Could not open this report.');
        await downloadReport(report);
    } catch (error) { alert(error.message); }
    finally { button.disabled = false; }
}));

// Sign out from any signed-in page.
document.querySelectorAll('[data-logout]').forEach(button => button.addEventListener('click', async () => {
    button.disabled = true;
    try {const response=await fetch('/api/auth/logout',{method:'POST'});const result=await response.json();location.assign(result.redirect||'/');}
    catch {location.assign('/');}
}));
