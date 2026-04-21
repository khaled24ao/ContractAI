/**
 * ContractAI v2.0 — Frontend Application
 *
 * Handles file upload, API communication, and rendering of analysis results
 * including ML/NLP insights, ensemble risk scoring, and negotiation suggestions.
 */

document.addEventListener('DOMContentLoaded', function () {
    const API_ENDPOINT = '/api/v1/analyze';
    const API_TEXT_ENDPOINT = '/api/v1/analyze/text';
    const MAX_FILE_SIZE = 16 * 1024 * 1024;

    const dropZone = document.getElementById('dropZone');
    const fileInput = document.getElementById('fileInput');
    const fileInfo = document.getElementById('fileInfo');
    const fileName = document.getElementById('fileName');
    const fileSize = document.getElementById('fileSize');
    const removeFileBtn = document.getElementById('removeFile');
    const contractTypeSelect = document.getElementById('contractType');
    const analyzeBtn = document.getElementById('analyzeBtn');
    const analysisTypeSelect = document.getElementById('analysisType');

    const uploadSection = document.getElementById('uploadSection');
    const loadingSection = document.getElementById('loadingSection');
    const resultsSection = document.getElementById('resultsSection');

    const loadingSteps = document.querySelectorAll('.loading-step');
    let currentFile = null;

    // ── Utilities ──────────────────────────────────

    function formatFileSize(bytes) {
        if (bytes < 1024) return bytes + ' B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
        return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    function escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    function showError(message) {
        const existing = document.querySelector('.error-toast');
        if (existing) existing.remove();
        const toast = document.createElement('div');
        toast.className = 'error-toast';
        toast.textContent = message;
        document.body.appendChild(toast);
        requestAnimationFrame(() => toast.classList.add('show'));
        setTimeout(() => {
            toast.classList.remove('show');
            setTimeout(() => toast.remove(), 300);
        }, 4000);
    }

    function showSuccess(message) {
        const existing = document.querySelector('.success-toast');
        if (existing) existing.remove();
        const toast = document.createElement('div');
        toast.className = 'success-toast';
        toast.textContent = message;
        document.body.appendChild(toast);
        requestAnimationFrame(() => toast.classList.add('show'));
        setTimeout(() => {
            toast.classList.remove('show');
            setTimeout(() => toast.remove(), 300);
        }, 3000);
    }

    // ── File Handling ──────────────────────────────

    function handleFile(file) {
        if (!file) return;
        if (file.size > MAX_FILE_SIZE) {
            showError('File too large. Max size is 16MB.');
            return;
        }
        currentFile = file;
        fileName.textContent = file.name;
        fileSize.textContent = formatFileSize(file.size);
        fileInfo.classList.add('active');
    }

    dropZone.addEventListener('click', () => fileInput.click());
    dropZone.addEventListener('dragover', (e) => { e.preventDefault(); dropZone.classList.add('drag-over'); });
    dropZone.addEventListener('dragleave', () => { dropZone.classList.remove('drag-over'); });
    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');
        const file = e.dataTransfer.files[0];
        if (file) handleFile(file);
    });

    fileInput.addEventListener('change', (e) => {
        const file = e.target.files[0];
        if (file) handleFile(file);
    });

    removeFileBtn.addEventListener('click', () => {
        currentFile = null;
        fileInput.value = '';
        fileInfo.classList.remove('active');
    });

    // ── Loading Animation ──────────────────────────

    async function runLoadingSteps() {
        const steps = ['Extracting text...', 'Running NLP pipeline...', 'AI clause analysis...', 'Computing risk ensemble...', 'Generating report...'];
        for (let i = 0; i < loadingSteps.length; i++) {
            loadingSteps.forEach((step, idx) => {
                step.classList.remove('active', 'completed');
                if (idx < i) step.classList.add('completed');
                if (idx === i) step.classList.add('active');
            });
            const stepText = loadingSteps[i].querySelector('.step-text');
            stepText.textContent = steps[i] || '';
            await new Promise(resolve => setTimeout(resolve, 500));
        }
        loadingSteps.forEach(step => step.classList.add('completed'));
    }

    // ── Main Analysis ──────────────────────────────

    async function analyzeWithFile() {
        if (!currentFile) {
            showError('Please upload a contract file.');
            return;
        }

        const formData = new FormData();
        formData.append('file', currentFile);
        formData.append('contract_type', contractTypeSelect.value);
        if (analysisTypeSelect && analysisTypeSelect.value) {
            formData.append('analysis_type', analysisTypeSelect.value);
        }

        uploadSection.style.display = 'none';
        loadingSection.style.display = 'block';
        resultsSection.style.display = 'none';

        runLoadingSteps();

        try {
            const response = await fetch(API_ENDPOINT, { method: 'POST', body: formData });
            const result = await response.json();

            loadingSection.style.display = 'none';

            if (result.success) {
                window.lastAnalysisData = result.data;
                renderResults(result.data);
                resultsSection.style.display = 'flex';
                resultsSection.scrollIntoView({ behavior: 'smooth' });
            } else {
                showError(result.message || result.error || 'Analysis failed. Please try again.');
                uploadSection.style.display = 'flex';
            }
        } catch (error) {
            loadingSection.style.display = 'none';
            showError('An error occurred. Please check your connection and try again.');
            uploadSection.style.display = 'flex';
        }
    }

    analyzeBtn.addEventListener('click', analyzeWithFile);

    document.getElementById('newAnalysisBtn').addEventListener('click', () => {
        currentFile = null;
        fileInput.value = '';
        fileInfo.classList.remove('active');
        resultsSection.style.display = 'none';
        uploadSection.style.display = 'flex';
        uploadSection.scrollIntoView({ behavior: 'smooth' });
    });

    document.getElementById('exportBtn').addEventListener('click', () => {
        const data = window.lastAnalysisData;
        if (data) exportToPDF(data);
        else showError('No analysis data to export.');
    });

    // ── Render Results ─────────────────────────────

    function renderResults(data) {
        // Summary
        document.getElementById('summaryText').textContent = data.summary || 'No summary available.';

        // AI Risk
        const riskScore = data.risk_score || 0;
        const riskLevel = data.risk_level || 'low';
        document.getElementById('riskValue').textContent = riskScore;
        document.getElementById('riskMeterFill').style.width = (riskScore * 10) + '%';
        const riskLevelEl = document.getElementById('riskLevel');
        riskLevelEl.textContent = riskLevel.toUpperCase();
        riskLevelEl.className = 'risk-level ' + riskLevel;

        // Ensemble Risk
        const ensemble = data.ensemble_risk;
        const ensembleBlock = document.getElementById('ensembleBlock');
        if (ensemble) {
            ensembleBlock.style.display = 'block';
            const eScore = ensemble.ensemble_risk_score || 0;
            const eLevel = ensemble.ensemble_risk_level || 'low';
            document.getElementById('ensembleValue').textContent = eScore.toFixed(1);
            document.getElementById('ensembleMeterFill').style.width = (eScore * 10) + '%';
            const eLevelEl = document.getElementById('ensembleLevel');
            eLevelEl.textContent = eLevel.toUpperCase();
            eLevelEl.className = 'risk-level ' + eLevel;
            const conf = ensemble.confidence || 0;
            document.getElementById('confidenceValue').textContent = (conf * 100).toFixed(0) + '%';
        } else {
            ensembleBlock.style.display = 'none';
        }

        // Recommendation
        const recBanner = document.getElementById('recommendationBanner');
        const rec = data.recommendation || 'sign';
        recBanner.className = 'recommendation-banner ' + rec;
        const recText = document.getElementById('recText');
        const recReason = document.getElementById('recReason');
        const recMap = {
            sign: 'SAFE TO SIGN',
            negotiate: 'NEGOTIATE FIRST',
            review: 'REVIEW RECOMMENDED',
            reject: 'DO NOT SIGN'
        };
        recText.textContent = recMap[rec] || recMap.review;
        recReason.textContent = data.recommendation_reason || '';

        // Dangerous clauses
        renderDangerousClauses(data.dangerous_clauses || []);
        renderMissingClauses(data.missing_clauses || []);
        renderObligations(data.key_obligations || {});
        renderDates(data.important_dates || []);
        renderFinancial(data.financial_terms || []);
        renderTermination(data.termination_conditions || []);
        renderQuestions(data.questions_to_ask || []);

        // Negotiation
        renderNegotiation(data.negotiation_priorities || []);

        // ML Insights
        const ml = data.ml_analysis;
        if (ml) {
            document.getElementById('mlInsights').style.display = 'block';
            renderReadability(ml.readability);
            renderNLPInsights(ml.nlp_analysis);
            renderSimilarity(ml.similarity);
            renderTemplate(ml.template_compliance);
            renderRiskDecomposition(ensemble);
        }

        if (data.request_id) {
            console.log('Analysis ID:', data.request_id);
        }
    }

    // ── Clause Renderers ───────────────────────────

    function renderDangerousClauses(clauses) {
        const container = document.getElementById('dangerousClausesList');
        if (!clauses.length) {
            container.innerHTML = '<div class="empty-state">No dangerous clauses detected.</div>';
            return;
        }
        container.innerHTML = clauses.map(c => `
            <div class="clause-card severity-${c.severity || 'medium'}">
                <div class="clause-title">${escapeHtml(c.clause || '')}</div>
                <div class="clause-reason">${escapeHtml(c.reason || '')}</div>
                ${c.negotiation_alternative ? `<div class="clause-suggestion">💡 ${escapeHtml(c.negotiation_alternative)}</div>` : ''}
            </div>
        `).join('');
    }

    function renderMissingClauses(clauses) {
        const container = document.getElementById('missingClausesList');
        if (!clauses.length) {
            container.innerHTML = '<div class="empty-state">No missing clauses identified.</div>';
            return;
        }
        container.innerHTML = clauses.map(c => `
            <div class="clause-card">
                <div class="clause-title">${escapeHtml(typeof c === 'string' ? c : (c.clause || ''))}</div>
            </div>
        `).join('');
    }

    function renderObligations(obligations) {
        const partyA = document.getElementById('obligationsA');
        const partyB = document.getElementById('obligationsB');
        const a = obligations.party_a || [];
        const b = obligations.party_b || [];
        partyA.innerHTML = a.length ? a.map(o => `<li>${escapeHtml(o)}</li>`).join('') : '<li class="empty-state">No obligations found</li>';
        partyB.innerHTML = b.length ? b.map(o => `<li>${escapeHtml(o)}</li>`).join('') : '<li class="empty-state">No obligations found</li>';
    }

    function renderDates(dates) {
        const container = document.getElementById('timeline');
        const section = document.getElementById('datesSection');
        if (!dates.length) { section.style.display = 'none'; return; }
        section.style.display = 'block';
        container.innerHTML = dates.map(d => `
            <div class="timeline-item">
                <div class="timeline-marker"></div>
                <div class="timeline-content">
                    <div class="timeline-event">${escapeHtml(d.event || '')}</div>
                    <div class="timeline-date">${escapeHtml(d.date || '')}</div>
                </div>
            </div>
        `).join('');
    }

    function renderFinancial(terms) {
        const container = document.getElementById('financialList');
        const section = document.getElementById('financialSection');
        if (!terms.length) { section.style.display = 'none'; return; }
        section.style.display = 'block';
        container.innerHTML = terms.map(t => `<li>${escapeHtml(typeof t === 'string' ? t : t.term || '')}</li>`).join('');
    }

    function renderTermination(conditions) {
        const container = document.getElementById('terminationList');
        const section = document.getElementById('terminationSection');
        if (!conditions.length) { section.style.display = 'none'; return; }
        section.style.display = 'block';
        container.innerHTML = conditions.map(c => `<li>${escapeHtml(c)}</li>`).join('');
    }

    function renderQuestions(questions) {
        const container = document.getElementById('questionsList');
        const section = document.getElementById('questionsSection');
        if (!questions.length) { section.style.display = 'none'; return; }
        section.style.display = 'block';
        container.innerHTML = questions.map(q => `<li>${escapeHtml(q)}</li>`).join('');
    }

    // ── Negotiation Renderer ───────────────────────

    function renderNegotiation(priorities) {
        const section = document.getElementById('negotiationSection');
        const container = document.getElementById('negotiationList');
        if (!priorities || !priorities.length) { section.style.display = 'none'; return; }
        section.style.display = 'block';
        container.innerHTML = priorities.map(p => `
            <div class="negotiation-item">
                <div class="neg-header">
                    <span class="neg-priority">#${p.priority || '?'}</span>
                    <span class="neg-issue">${escapeHtml(p.issue || '')}</span>
                </div>
                ${p.current_term ? `<div class="neg-detail"><strong>Current:</strong> ${escapeHtml(p.current_term)}</div>` : ''}
                ${p.suggested_change ? `<div class="neg-detail"><strong>Suggest:</strong> ${escapeHtml(p.suggested_change)}</div>` : ''}
                ${p.justification ? `<div class="neg-detail"><strong>Why:</strong> ${escapeHtml(p.justification)}</div>` : ''}
            </div>
        `).join('');
    }

    // ── ML Insight Renderers ───────────────────────

    function renderReadability(read) {
        const card = document.getElementById('readabilityCard');
        if (!read) { card.style.display = 'none'; return; }
        card.style.display = 'block';

        const metrics = document.getElementById('readabilityMetrics');
        metrics.innerHTML = `
            <div class="metric-item">
                <span class="metric-label">Reading Ease</span>
                <span class="metric-value">${read.flesch_reading_ease}</span>
                <span class="metric-sub">Flesch Score</span>
            </div>
            <div class="metric-item">
                <span class="metric-label">Grade Level</span>
                <span class="metric-value">${read.flesch_kincaid_grade}</span>
                <span class="metric-sub">${escapeHtml(read.grade_label || '')}</span>
            </div>
            <div class="metric-item">
                <span class="metric-label">Fog Index</span>
                <span class="metric-value">${read.gunning_fog_index}</span>
                <span class="metric-sub">Gunning Fog</span>
            </div>
            <div class="metric-item">
                <span class="metric-label">Legal Jargon</span>
                <span class="metric-value">${(read.legal_jargon_density * 100).toFixed(1)}%</span>
                <span class="metric-sub">${read.legal_jargon_count} terms</span>
            </div>
            <div class="metric-item">
                <span class="metric-label">Complex Words</span>
                <span class="metric-value">${read.complex_word_percentage}%</span>
                <span class="metric-sub">${read.complex_word_count} words</span>
            </div>
            <div class="metric-item">
                <span class="metric-label">Sentences</span>
                <span class="metric-value">${read.sentence_count}</span>
                <span class="metric-sub">Avg ${read.avg_sentence_length} words</span>
            </div>
        `;

        document.getElementById('readabilityNote').textContent = read.recommendation || '';
    }

    function renderNLPInsights(nlp) {
        const card = document.getElementById('nlpCard');
        if (!nlp) { card.style.display = 'none'; return; }
        card.style.display = 'block';

        const container = document.getElementById('entitiesContainer');
        const entities = nlp.entities || [];

        if (entities.length > 0) {
            const labelMap = { PERSON: 'person', ORG: 'org', DATE: 'date', MONEY: 'money' };
            container.innerHTML = entities.slice(0, 30).map(e => {
                const cls = labelMap[e.label] || 'other';
                return `<span class="entity-tag ${cls}">${escapeHtml(e.text)} <small>${e.label}</small></span>`;
            }).join('');
        } else {
            container.innerHTML = '<span class="empty-state">No entities detected</span>';
        }

        const stats = document.getElementById('nlpStats');
        const riskPhrases = nlp.high_risk_phrases_found || [];
        const anomalies = nlp.anomalous_clauses || [];
        stats.innerHTML = `
            ${nlp.word_count ? `<span>📝 ${nlp.word_count} words</span> · ` : ''}
            <span>📊 ${nlp.sentence_count || 0} sentences</span> · 
            <span>⚠️ ${riskPhrases.length} high-risk phrases</span> · 
            <span>🔴 ${anomalies.length} anomalies</span> · 
            <span>🌐 Language: ${nlp.language || 'en'} (${((nlp.language_confidence || 0) * 100).toFixed(0)}%)</span>
        `;
    }

    function renderSimilarity(sim) {
        const card = document.getElementById('similarityCard');
        if (!sim) { card.style.display = 'none'; return; }
        card.style.display = 'block';

        const container = document.getElementById('similarityMatches');
        const matches = sim.matches || [];

        if (matches.length === 0) {
            container.innerHTML = '<div class="empty-state">No dangerous clause patterns detected ✅</div>';
            return;
        }

        container.innerHTML = matches.slice(0, 8).map(m => `
            <div class="similarity-match">
                <div class="sim-category">${escapeHtml(m.category?.replace(/_/g, ' ') || '')}</div>
                <div class="sim-clause">"${escapeHtml(m.clause_preview?.substring(0, 150) || '')}"</div>
                <div class="sim-score">Similarity: ${(m.score * 100).toFixed(0)}%</div>
            </div>
        `).join('');
    }

    function renderTemplate(template) {
        const card = document.getElementById('templateCard');
        if (!template) { card.style.display = 'none'; return; }
        card.style.display = 'block';

        const meters = document.getElementById('templateMeters');
        const compScore = template.compliance_score || 0;
        const covScore = template.coverage_score || 0;

        function barClass(score) {
            if (score >= 75) return 'good';
            if (score >= 50) return 'warn';
            return 'bad';
        }

        meters.innerHTML = `
            <div class="template-meter-item">
                <label>Required Clause Compliance</label>
                <div class="progress-bar"><div class="progress-fill ${barClass(compScore)}" style="width: ${compScore}%"></div></div>
                <span class="template-score">${compScore.toFixed(0)}% (${template.required_present}/${template.total_required})</span>
            </div>
            <div class="template-meter-item">
                <label>Overall Coverage</label>
                <div class="progress-bar"><div class="progress-fill ${barClass(covScore)}" style="width: ${covScore}%"></div></div>
                <span class="template-score">${covScore.toFixed(0)}%</span>
            </div>
        `;

        const missing = document.getElementById('templateMissing');
        const reqMissing = template.required_missing || [];
        if (reqMissing.length > 0) {
            missing.innerHTML = `
                <p style="font-size:0.8125rem; color:var(--warning); margin-bottom:0.375rem; font-weight:500;">⚠️ Missing Required Clauses:</p>
                <ul class="template-missing-list">
                    ${reqMissing.map(c => `<li>${escapeHtml(c)}</li>`).join('')}
                </ul>
            `;
        } else {
            missing.innerHTML = '<p style="font-size:0.8125rem; color:var(--success);">✅ All required clauses present</p>';
        }
    }

    function renderRiskDecomposition(ensemble) {
        const card = document.getElementById('riskDecompCard');
        if (!ensemble || !ensemble.signals) { card.style.display = 'none'; return; }
        card.style.display = 'block';

        const bars = document.getElementById('riskBars');
        const signals = ensemble.signals || [];
        const nameMap = {
            ai_score: 'AI Model',
            nlp_heuristic: 'NLP Analysis',
            similarity: 'Clause Similarity',
            readability: 'Readability',
            complexity: 'Complexity'
        };

        bars.innerHTML = signals.map(s => `
            <div class="risk-bar-item">
                <div class="risk-bar-label">
                    <span>${nameMap[s.name] || s.name}</span>
                    <span>${s.normalized_score.toFixed(1)}/10 (${(s.weight * 100).toFixed(0)}%)</span>
                </div>
                <div class="risk-bar"><div class="risk-bar-fill" style="width: ${s.normalized_score * 10}%"></div></div>
            </div>
        `).join('');

        const factors = document.getElementById('riskFactors');
        const topFactors = ensemble.top_risk_factors || [];
        if (topFactors.length > 0) {
            factors.innerHTML = topFactors.map(f => `<div class="risk-factor-item">⚡ ${escapeHtml(f)}</div>`).join('');
        } else {
            factors.innerHTML = '';
        }
    }

    // ── Export ──────────────────────────────────────

    function exportToPDF(data) {
        const printWindow = window.open('', '_blank');
        if (!printWindow) { showError('Please allow popups to export.'); return; }

        const html = `
            <!DOCTYPE html>
            <html>
            <head>
                <title>Contract Analysis Report — ContractAI</title>
                <style>
                    body { font-family: 'Segoe UI', Arial, sans-serif; padding: 40px; max-width: 800px; margin: 0 auto; color: #1a1a1a; }
                    h1 { color: #4f46e5; border-bottom: 2px solid #4f46e5; padding-bottom: 10px; font-size: 24px; }
                    h2 { color: #333; margin-top: 24px; font-size: 18px; }
                    .score { font-size: 42px; font-weight: bold; }
                    .low { color: #10b981; } .medium { color: #f59e0b; } .high, .critical { color: #ef4444; }
                    .rec { padding: 12px; border-radius: 6px; margin: 16px 0; font-weight: 600; }
                    .sign { background: #dcfce7; color: #166534; }
                    .negotiate { background: #fef3c7; color: #92400e; }
                    .reject { background: #fee2e2; color: #991b1b; }
                    .review { background: #e0e7ff; color: #3730a3; }
                    ul { padding-left: 20px; } li { margin: 6px 0; }
                    .meta { color: #666; font-size: 12px; margin-top: 40px; border-top: 1px solid #e5e7eb; padding-top: 16px; }
                    table { width: 100%; border-collapse: collapse; margin: 12px 0; }
                    th, td { text-align: left; padding: 8px; border-bottom: 1px solid #e5e7eb; font-size: 13px; }
                    th { background: #f9fafb; font-weight: 600; }
                </style>
            </head>
            <body>
                <h1>📄 Contract Analysis Report</h1>
                <h2>Risk Assessment</h2>
                <div class="score ${data.risk_level}">${data.risk_score}/10</div>
                <p>Risk Level: ${data.risk_level?.toUpperCase() || 'N/A'}</p>
                ${data.ensemble_risk ? `<p>Ensemble Score: ${data.ensemble_risk.ensemble_risk_score?.toFixed(1)}/10 (Confidence: ${((data.ensemble_risk.confidence || 0) * 100).toFixed(0)}%)</p>` : ''}
                
                <h2>Recommendation</h2>
                <div class="rec ${data.recommendation}">${data.recommendation?.toUpperCase() || 'REVIEW'}: ${data.recommendation_reason || ''}</div>
                
                <h2>Summary</h2>
                <p>${escapeHtml(data.summary || 'No summary available.')}</p>
                
                ${data.dangerous_clauses?.length ? `
                <h2>Dangerous Clauses</h2>
                <ul>${data.dangerous_clauses.map(c => `<li><strong>${escapeHtml(c.clause || '')}</strong>: ${escapeHtml(c.reason || '')}${c.negotiation_alternative ? ` <em>(Suggest: ${escapeHtml(c.negotiation_alternative)})</em>` : ''}</li>`).join('')}</ul>
                ` : ''}
                
                ${data.missing_clauses?.length ? `
                <h2>Missing Clauses</h2>
                <ul>${data.missing_clauses.map(c => `<li>${escapeHtml(typeof c === 'string' ? c : c.clause || '')}</li>`).join('')}</ul>
                ` : ''}
                
                ${data.ml_analysis?.readability ? `
                <h2>Readability Analysis</h2>
                <table>
                    <tr><th>Metric</th><th>Value</th></tr>
                    <tr><td>Flesch Reading Ease</td><td>${data.ml_analysis.readability.flesch_reading_ease}</td></tr>
                    <tr><td>Grade Level</td><td>${data.ml_analysis.readability.flesch_kincaid_grade} (${data.ml_analysis.readability.grade_label})</td></tr>
                    <tr><td>Gunning Fog</td><td>${data.ml_analysis.readability.gunning_fog_index}</td></tr>
                    <tr><td>Legal Jargon</td><td>${(data.ml_analysis.readability.legal_jargon_density * 100).toFixed(1)}%</td></tr>
                </table>
                ` : ''}
                
                <div class="meta">
                    <p>Generated: ${new Date().toLocaleString()}</p>
                    ${data.request_id ? `<p>Analysis ID: ${data.request_id}</p>` : ''}
                    ${data.model_used ? `<p>Model: ${data.model_used}</p>` : ''}
                    <p>Powered by ContractAI v2.0 — AI + ML Pipeline</p>
                </div>
            </body>
            </html>
        `;

        printWindow.document.write(html);
        printWindow.document.close();
        setTimeout(() => { printWindow.print(); }, 250);
    }

    // ── Prevent Accidental Close ───────────────────

    window.addEventListener('beforeunload', (e) => {
        if (currentFile) { e.preventDefault(); e.returnValue = ''; }
    });

    console.log('ContractAI v2.0.0 initialized — ML pipeline active');
});