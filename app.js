/**
 * Bloomberg Pro | Financial War Room & Alert Engine
 * Full-Featured Frontend Controller with Taiwan Market Features
 */

// ─────────────────────────────────────────────────────────────────────────────
// STATE & CONFIG
// ─────────────────────────────────────────────────────────────────────────────
const state = {
    currentTab: 'trending',
    loadedTabs: new Set(),
    currentQuoteSymbol: '8299', // Default to 8299 群聯
    currentQuoteData: null,
    chartPeriod: '3mo',
    chartHistory: [],
    quantStrategy: 'ma_cross',
    quantPeriod: '1y',
    currentQuantData: null,
    alerts: [],
    marketStatus: null,
    favorites: JSON.parse(localStorage.getItem('tw_favorites') || '["8299", "2330", "2492"]')
};

// ─────────────────────────────────────────────────────────────────────────────
// UTILITIES
// ─────────────────────────────────────────────────────────────────────────────
const formatNumber = (num, decimals = 0) => {
    if (num === null || num === undefined || isNaN(num)) return '--';
    return new Intl.NumberFormat('en-US', {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals
    }).format(num);
};

const showToast = (message, type = 'info') => {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.textContent = message;
    container.appendChild(toast);

    setTimeout(() => {
        toast.style.opacity = '0';
        toast.style.transform = 'translateX(30px)';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
};

// ─────────────────────────────────────────────────────────────────────────────
// CLOCK & HEADER STATUS & TAIWAN MARKET INDICES
// ─────────────────────────────────────────────────────────────────────────────
const initClock = () => {
    const updateTime = () => {
        const now = new Date();
        const clockEl = document.getElementById('clock');
        if (clockEl) {
            clockEl.textContent = now.toLocaleTimeString('zh-TW', { hour12: false });
        }
    };
    updateTime();
    setInterval(updateTime, 1000);
};

const updateMarketHeaderBadge = (market) => {
    const dot = document.getElementById('market-dot');
    const text = document.getElementById('market-status-text');
    const box = document.getElementById('market-status-box');

    if (!market || !dot || !text) return;

    if (market.is_open) {
        dot.className = 'pulse-dot';
        text.textContent = '台股盤中正常交易中';
        box.title = market.reason;
    } else {
        dot.className = 'pulse-dot closed';
        text.textContent = '台股已休市';
        box.title = market.reason;
    }
};

async function fetchTwIndices() {
    try {
        const res = await fetch('/api/tw/indices');
        const json = await res.json();
        if (json.success && json.indices) {
            json.indices.forEach(idx => {
                const isTaiex = idx.code === 't00';
                const priceEl = document.getElementById(isTaiex ? 't-taiex-price' : 't-tpex-price');
                const chgEl = document.getElementById(isTaiex ? 't-taiex-chg' : 't-tpex-chg');

                if (priceEl && chgEl) {
                    priceEl.textContent = formatNumber(idx.price, 2);
                    const isUp = idx.change >= 0;
                    const sign = isUp ? '+' : '';
                    chgEl.textContent = `${sign}${idx.change.toFixed(2)} (${sign}${idx.change_pct.toFixed(2)}%)`;
                    chgEl.className = `ticker-change ${isUp ? 'text-green' : 'text-red'}`;
                    chgEl.style.background = isUp ? 'var(--color-up-bg)' : 'var(--color-down-bg)';
                }
            });
        }
    } catch (e) {
        console.error("Failed to fetch TW indices:", e);
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// NAVIGATION TABS CONTROLLER
// ─────────────────────────────────────────────────────────────────────────────
const initTabs = () => {
    const tabBtns = document.querySelectorAll('.tab-btn');
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const targetId = btn.getAttribute('data-target');
            switchTab(targetId);
        });
    });
};

const switchTab = (targetId) => {
    state.currentTab = targetId;

    document.querySelectorAll('.tab-btn').forEach(b => {
        b.classList.toggle('active', b.getAttribute('data-target') === targetId);
    });

    document.querySelectorAll('.tab-pane').forEach(p => {
        p.classList.toggle('active', p.id === targetId);
    });

    if (targetId === 'tide') {
        initTideTab();
    } else if (targetId === 'alerts') {
        loadAlerts();
        loadAlertLogs();
    } else if (!state.loadedTabs.has(targetId)) {
        state.loadedTabs.add(targetId);
        loadTabData(targetId);
    }
};

const loadTabData = (tabId) => {
    switch (tabId) {
        case 'trending':
            fetchAllTrending();
            break;
        case 'institutional':
            fetchInstitutionalData();
            break;
        case 'global':
            fetchGlobalWatchlist();
            break;
        case 'tide':
            initTideTab();
            break;
        case 'quote':
            loadQuickQuote(state.currentQuoteSymbol);
            break;
        case 'watchlist':
            renderWatchlistTable();
            break;
        case 'alerts':
            loadAlerts();
            loadAlertLogs();
            break;
    }
};

// ─────────────────────────────────────────────────────────────────────────────
// TAB 1: 4-QUADRANT TRENDING & GAINERS/LOSERS
// ─────────────────────────────────────────────────────────────────────────────
async function fetchAllTrending() {
    const timeEl = document.getElementById('trending-time');
    if (timeEl) timeEl.textContent = `最後更新時間：${new Date().toLocaleTimeString('zh-TW')} (連線中...)`;

    const volumeUrl = `/api/yahoo/_td-stock/api/resource/StockServices.rank;limit=20;sortBy=-volume`;
    const turnoverUrl = `/api/yahoo/_td-stock/api/resource/StockServices.rank;limit=20;sortBy=-turnoverK`;
    const gainersUrl = `/api/yahoo/_td-stock/api/resource/StockServices.rank;limit=20;sortBy=-changePercent`;
    const losersUrl = `/api/yahoo/_td-stock/api/resource/StockServices.rank;limit=20;sortBy=changePercent`;

    const renderTable = async (url, containerId, mode) => {
        const container = document.getElementById(containerId);
        try {
            const res = await fetch(url);
            const data = await res.json();
            container.innerHTML = '';

            const tmpl = document.getElementById('trending-row-template');
            if (!data.list || data.list.length === 0) {
                container.innerHTML = '<div class="data-row">暫無榜單數據</div>';
                return;
            }

            data.list.forEach((item, index) => {
                const clone = tmpl.content.cloneNode(true);
                const sym = item.symbol.split('.')[0];

                clone.querySelector('.col-rank').textContent = index + 1;
                clone.querySelector('.col-symbol').textContent = sym;
                clone.querySelector('.col-name').textContent = item.name;
                clone.querySelector('.col-price').textContent = item.price;

                const chgEl = clone.querySelector('.col-change');
                chgEl.textContent = item.changePercent;

                // Highlight Limit-Up (+10%) or Limit-Down (-10%)
                const pctVal = parseFloat(item.changePercent.replace('%', '').replace('+', '')) || 0;
                if (pctVal >= 9.8) {
                    chgEl.classList.add('up');
                    chgEl.textContent = `${item.changePercent} 漲停`;
                } else if (pctVal <= -9.8) {
                    chgEl.classList.add('down');
                    chgEl.textContent = `${item.changePercent} 跌停`;
                } else if (item.changePercent.includes('+')) {
                    chgEl.classList.add('up');
                } else if (item.changePercent.includes('-')) {
                    chgEl.classList.add('down');
                } else {
                    chgEl.classList.add('flat');
                }

                let valText = '';
                if (mode === 'volume') {
                    valText = `${formatNumber(Math.floor((item.volume || 0) / 1000))} 張`;
                } else if (mode === 'turnover') {
                    valText = `${formatNumber((item.turnoverK || 0) / 100000, 2)} 億`;
                } else {
                    valText = item.volume ? `${formatNumber(Math.floor(item.volume / 1000))} 張` : '--';
                }
                clone.querySelector('.col-value').textContent = valText;

                const alertBtn = clone.querySelector('.btn-mini-alert');
                alertBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    openNewAlertModal({
                        symbol: sym,
                        name: item.name,
                        price: parseFloat(item.price) || 0
                    });
                });

                const row = clone.querySelector('.data-row');
                row.style.cursor = 'pointer';
                row.addEventListener('click', () => {
                    switchTab('quote');
                    loadQuickQuote(sym);
                });

                container.appendChild(clone);
            });

            if (data.rankTime && timeEl) {
                timeEl.textContent = `Yahoo 伺服器時間：${new Date(data.rankTime).toLocaleTimeString('zh-TW')} (盤中即時)`;
            }
        } catch (e) {
            console.error(`Error loading ${containerId}:`, e);
            container.innerHTML = '<div class="data-row text-red">無法取得資料</div>';
        }
    };

    await Promise.all([
        renderTable(volumeUrl, 'trending-volume-table', 'volume'),
        renderTable(turnoverUrl, 'trending-turnover-table', 'turnover'),
        renderTable(gainersUrl, 'trending-gainers-table', 'gainers'),
        renderTable(losersUrl, 'trending-losers-table', 'losers'),
        loadMarketRadar()
    ]);
}

// ─────────────────────────────────────────────────────────────────────────────
// MARKET-WIDE DAILY AI MULTI-FACTOR RADAR (TOP 5 BUYS & TOP 5 SELL ALERTS)
// ─────────────────────────────────────────────────────────────────────────────
async function loadMarketRadar(force = false) {
    const buyContainer = document.getElementById('radar-buys-list');
    const sellContainer = document.getElementById('radar-sells-list');
    const timeEl = document.getElementById('radar-updated-time');

    if (force && buyContainer) {
        buyContainer.innerHTML = '<div class="loading-state">重新掃描台股核心標的多空雷達中...</div>';
    }

    try {
        const res = await fetch('/api/quant/radar');
        const json = await res.json();

        if (json.success) {
            if (timeEl) timeEl.textContent = `最後掃描：${json.updated_at || '剛剛'} (掃描 ${json.total_scanned} 檔核心標的)`;
            renderRadarList(buyContainer, json.buy_picks || [], 'buy');
            renderRadarList(sellContainer, json.sell_alerts || [], 'sell');
            if (force) showToast('全市場 AI 多空決策雷達掃描完成！', 'success');
        } else {
            if (buyContainer) buyContainer.innerHTML = '<div class="data-row text-red">雷達掃描失敗</div>';
        }
    } catch (e) {
        console.error("Error loading market radar:", e);
        if (buyContainer) buyContainer.innerHTML = '<div class="data-row text-red">無法連線至量化雷達後端</div>';
    }
}

function renderRadarList(container, items, type) {
    if (!container) return;
    if (!items || items.length === 0) {
        container.innerHTML = '<div class="loading-state">暫無標的資料</div>';
        return;
    }

    container.innerHTML = '';
    items.forEach((item, idx) => {
        const card = document.createElement('div');
        card.className = 'radar-card-item';
        card.title = `點擊查看 ${item.name} (${item.code}) 完整決策研報與量化點位`;
        card.onclick = () => jumpToStockQuote(item.code);

        const suffix = item.market === 'TPEx' ? '.TWO' : '.TW';
        const isBuy = type === 'buy';

        card.innerHTML = `
            <div class="radar-item-top">
                <div class="radar-stock-info">
                    <span class="radar-stock-rank">#${idx + 1}</span>
                    <span class="radar-stock-name">${item.name}</span>
                    <span class="radar-stock-code">${item.code}${suffix}</span>
                </div>
                <div class="radar-price-wrap">
                    <span class="radar-price">$${formatNumber(item.price, 2)}</span>
                    <span class="radar-score-badge ${item.badge_class || (isBuy ? 'badge-buy' : 'badge-sell')}">
                        ${item.score}分 · ${item.rating_label ? item.rating_label.split(' ')[0] : ''}
                    </span>
                </div>
            </div>
            <div class="radar-item-mid">
                <span>建議進場: <strong class="radar-level-tag text-cyan">$${item.entry}</strong></span>
                <span>目標: <strong class="radar-level-tag text-red">$${item.target} (+${item.potential_gain_pct}%)</strong></span>
                <span>停損: <strong class="radar-level-tag text-green">$${item.stop_loss}</strong></span>
                <span>風報比: <strong class="radar-level-tag text-gold">${item.rr_ratio}</strong></span>
            </div>
            <div class="radar-item-reason">
                ${isBuy ? '💡' : '⚠️'} ${item.reason}
            </div>
        `;
        container.appendChild(card);
    });
}

function jumpToStockQuote(code) {
    switchTab('quote');
    loadQuickQuote(code);
}
window.jumpToStockQuote = jumpToStockQuote;
window.loadMarketRadar = loadMarketRadar;

// ─────────────────────────────────────────────────────────────────────────────
// TAB 2: INSTITUTIONAL INVESTORS
// ─────────────────────────────────────────────────────────────────────────────
async function fetchInstitutionalData() {
    const endpoints = {
        'foreign-buy': '/api/yahoo/_td-stock/api/resource/StockServices.rank;exchange=ALL;limit=15;sortBy=-foreignOverbought',
        'foreign-sell': '/api/yahoo/_td-stock/api/resource/StockServices.rank;exchange=ALL;limit=15;sortBy=foreignOversold',
        'trust-buy': '/api/yahoo/_td-stock/api/resource/StockServices.rank;exchange=ALL;limit=15;sortBy=-investmentTrustOverbought',
        'trust-sell': '/api/yahoo/_td-stock/api/resource/StockServices.rank;exchange=ALL;limit=15;sortBy=investmentTrustOversold',
        'dealer-buy': '/api/yahoo/_td-stock/api/resource/StockServices.rank;exchange=ALL;limit=15;sortBy=-dealerOverbought',
        'dealer-sell': '/api/yahoo/_td-stock/api/resource/StockServices.rank;exchange=ALL;limit=15;sortBy=dealerOversold'
    };

    const fetchAndRender = async (key, containerId) => {
        const container = document.getElementById(containerId);
        try {
            const res = await fetch(endpoints[key]);
            const data = await res.json();
            container.innerHTML = '';
            const tmpl = document.getElementById('table-row-template');

            if (!data.list || data.list.length === 0) {
                container.innerHTML = '<div class="data-row">無資料</div>';
                return;
            }

            data.list.forEach(item => {
                const clone = tmpl.content.cloneNode(true);
                const sym = item.symbol.split('.')[0];
                clone.querySelector('.col-symbol').textContent = sym;
                clone.querySelector('.col-name').textContent = item.name;

                const val = item.overboughtK || item.oversoldK || 0;
                clone.querySelector('.col-value').textContent = `${formatNumber(val)} 張`;

                const alertBtn = clone.querySelector('.btn-mini-alert');
                alertBtn.addEventListener('click', (e) => {
                    e.stopPropagation();
                    openNewAlertModal({ symbol: sym, name: item.name });
                });

                const row = clone.querySelector('.data-row');
                row.style.cursor = 'pointer';
                row.addEventListener('click', () => {
                    switchTab('quote');
                    loadQuickQuote(sym);
                });

                container.appendChild(clone);
            });

            if (data.rankTime) {
                const rankDate = new Date(data.rankTime);
                const yyyy = rankDate.getFullYear();
                const mm = String(rankDate.getMonth() + 1).padStart(2, '0');
                const dd = String(rankDate.getDate()).padStart(2, '0');
                const dateEl = document.getElementById('inst-date');
                if (dateEl) {
                    dateEl.textContent = `資料更新日期：${yyyy}-${mm}-${dd} (合併上市櫃數據)`;
                }
            }
        } catch (e) {
            console.error(`Failed to fetch ${key}:`, e);
            container.innerHTML = '<div class="data-row text-red">無法取得資料</div>';
        }
    };

    await Promise.all([
        fetchAndRender('foreign-buy', 'foreign-buy-table'),
        fetchAndRender('foreign-sell', 'foreign-sell-table'),
        fetchAndRender('trust-buy', 'trust-buy-table'),
        fetchAndRender('trust-sell', 'trust-sell-table'),
        fetchAndRender('dealer-buy', 'dealer-buy-table'),
        fetchAndRender('dealer-sell', 'dealer-sell-table')
    ]);
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 3: GLOBAL WATCHLIST
// ─────────────────────────────────────────────────────────────────────────────
async function fetchGlobalWatchlist() {
    const container = document.getElementById('global-cards-container');
    const updateEl = document.getElementById('global-last-update');

    try {
        const res = await fetch('/api/global/watchlist');
        const json = await res.json();

        if (json.success && json.data) {
            container.innerHTML = '';
            json.data.forEach(item => {
                const card = document.createElement('div');
                card.className = 'global-card';
                card.style.cursor = 'pointer';

                const isUp = item.change >= 0;
                const sign = isUp ? '+' : '';
                const chgClass = isUp ? 'text-green' : 'text-red';
                const bgClass = isUp ? 'var(--color-up-bg)' : 'var(--color-down-bg)';

                card.innerHTML = `
                    <div class="g-card-top">
                        <span class="g-card-cat">${item.category}</span>
                        <span class="g-card-sym">${item.symbol}</span>
                    </div>
                    <div class="g-card-name" title="${item.name}">${item.name}</div>
                    <div class="g-card-price-row">
                        <div class="g-card-price">${formatNumber(item.price, 2)}</div>
                        <div class="g-card-chg ${chgClass}" style="background: ${bgClass}">
                            ${sign}${item.change.toFixed(2)} (${sign}${item.change_pct.toFixed(2)}%)
                        </div>
                    </div>
                `;

                card.addEventListener('click', () => {
                    switchTab('quote');
                    loadQuickQuote(item.symbol);
                });

                container.appendChild(card);
            });

            if (updateEl) {
                updateEl.textContent = `最後更新時間：${new Date().toLocaleTimeString('zh-TW')} (連線正常)`;
            }
        }
    } catch (e) {
        console.error("Failed to load global watchlist:", e);
        container.innerHTML = '<div class="data-row text-red">無法取得全球宏觀數據</div>';
    }

    // Also fetch FRED macroeconomic series
    fetchFredMacro();
}

async function fetchFredMacro() {
    const container = document.getElementById('fred-cards-container');
    const updateEl = document.getElementById('fred-last-update');
    if (!container) return;

    try {
        const res = await fetch('/api/global/fred');
        const json = await res.json();

        if (json.success && json.data) {
            container.innerHTML = '';
            json.data.forEach(item => {
                const card = document.createElement('div');
                card.className = 'fred-card';

                const isUp = (item.change || 0) >= 0;
                const sign = isUp ? '+' : '';
                const chgClass = isUp ? 'text-green' : 'text-red';

                card.innerHTML = `
                    <div class="fred-card-top">
                        <span class="fred-card-cat">${item.cat}</span>
                        <span class="fred-card-badge ${item.badge_class || 'badge-neutral'}">${item.badge}</span>
                    </div>
                    <div class="fred-card-name">${item.name}</div>
                    <div class="fred-card-val-row">
                        <span class="fred-card-val">${formatNumber(item.value, item.unit === '%' ? 2 : 1)}${item.unit}</span>
                        <span class="fred-card-chg ${chgClass}">前期 ${formatNumber(item.prev, item.unit === '%' ? 2 : 1)}${item.unit} (${sign}${formatNumber(item.change, 2)})</span>
                    </div>
                    ${item.extra ? `<div class="fred-card-extra">${item.extra}</div>` : ''}
                    <div class="fred-card-desc">${item.desc}</div>
                    <div class="fred-card-date">更新日期：${item.date}</div>
                `;
                container.appendChild(card);
            });

            if (updateEl && json.last_updated) {
                updateEl.textContent = `最後更新：${json.last_updated} (聖路易聯儲 FRED 官方連線正常)`;
            }
        } else {
            container.innerHTML = '<div class="data-row text-muted">暫無聯準會總經數據</div>';
        }
    } catch (e) {
        console.error("Failed to load FRED macro:", e);
        container.innerHTML = '<div class="data-row text-red">無法取得聯準會總經指標數據</div>';
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB: 臺灣三大法人資金潮汐 · 110大產業板塊資金數據 (Sector Capital Tide)
// ─────────────────────────────────────────────────────────────────────────────
const TIDE_COLORS = [
    '#9a671f', '#b83b3b', '#1d7a4a', '#57534c', '#736d64',
    '#855615', '#9e2a2a', '#16653c', '#6b665d', '#4a463f'
];

const tideState = {
    initialized: false,
    date: '',
    sectors: [],
    activeFilterState: null,
    searchQuery: '',
    selectedSector: null
};

function getTideState(net5, mom) {
    if (net5 >= 0 && mom >= 0) return { key: 'rising', label: '🌊 漲潮', color: '#b83b3b' };
    if (net5 >= 0 && mom < 0) return { key: 'rotating', label: '🔄 輪動', color: '#9a671f' };
    if (net5 < 0 && mom >= 0) return { key: 'watching', label: '👀 觀望', color: '#57534c' };
    return { key: 'ebbing', label: '📉 退潮', color: '#1d7a4a' };
}

async function loadTideData(force = false) {
    const dateEl = document.getElementById('tide-data-date');
    const tableBody = document.getElementById('tide-table-body');
    if (!tideState.sectors || tideState.sectors.length === 0 || force) {
        if (tableBody) {
            tableBody.innerHTML = '<tr><td colspan="8" class="loading-state">⏳ 載入全市場 110 大族群三大法人資金數據中...</td></tr>';
        }
    }

    try {
        const res = await fetch('/api/tide');
        const json = await res.json();

        if (json && json.sectors && json.sectors.length > 0) {
            if (dateEl) {
                dateEl.textContent = json.date || new Date().toISOString().split('T')[0];
            }

            tideState.date = json.date;
            tideState.sectors = json.sectors.map((s, i) => ({
                id: `sec-${i}`,
                name: s.name,
                stocks: s.stocks || [],
                color: TIDE_COLORS[i % TIDE_COLORS.length],
                net_1d_yi: typeof s.net_1d_yi === 'number' ? s.net_1d_yi : (parseFloat(s.net_1d_yi) || 0),
                net_5d_yi: typeof s.net_5d_yi === 'number' ? s.net_5d_yi : (parseFloat(s.net_5d_yi) || 0),
                net_20d_yi: typeof s.net_20d_yi === 'number' ? s.net_20d_yi : (parseFloat(s.net_20d_yi) || 0),
                chg_1d: typeof s.chg_1d === 'number' ? s.chg_1d : (parseFloat(s.chg_1d) || 0),
                chg_5d: typeof s.chg_5d === 'number' ? s.chg_5d : (parseFloat(s.chg_5d) || 0),
                inflow_streak: s.inflow_streak || 0
            }));

            tideState.sectors.sort((a, b) => b.net_5d_yi - a.net_5d_yi);

            updateTideKpis();
            renderTideTable();
            if (force) showToast('已成功更新三大法人資金流向數據！', 'success');
            return;
        }
    } catch (e) {
        console.error("Failed to load tide data from /api/tide:", e);
    }

    if (dateEl) dateEl.textContent = '連線異常，使用暫存數據';
    renderTideTable();
}

function updateTideKpis() {
    const sectors = tideState.sectors || [];
    let cRising = 0, cRotating = 0, cWatching = 0, cEbbing = 0;
    let bullCount = 0;
    let contraCandidate = null;
    let maxContraMom = -Infinity;

    sectors.forEach(s => {
        const st = getTideState(s.net_5d_yi, s.net_1d_yi);
        if (st.key === 'rising') cRising++;
        else if (st.key === 'rotating') cRotating++;
        else if (st.key === 'watching') cWatching++;
        else if (st.key === 'ebbing') cEbbing++;

        if (s.net_5d_yi > 0) bullCount++;

        if ((st.key === 'watching' || st.key === 'ebbing') && s.net_1d_yi > maxContraMom) {
            maxContraMom = s.net_1d_yi;
            contraCandidate = s;
        }
    });

    const elAll = document.getElementById('count-all');
    const elRising = document.getElementById('count-rising');
    const elRotating = document.getElementById('count-rotating');
    const elWatching = document.getElementById('count-watching');
    const elEbbing = document.getElementById('count-ebbing');

    if (elAll) elAll.textContent = sectors.length;
    if (elRising) elRising.textContent = cRising;
    if (elRotating) elRotating.textContent = cRotating;
    if (elWatching) elWatching.textContent = cWatching;
    if (elEbbing) elEbbing.textContent = cEbbing;

    const contraEl = document.getElementById('contra-info');
    if (contraEl) {
        if (contraCandidate && maxContraMom > 0) {
            contraEl.textContent = `${contraCandidate.name} (+${maxContraMom.toFixed(1)}億)`;
            contraEl.style.cursor = 'pointer';
            contraEl.onclick = () => selectTideSector(contraCandidate);
        } else {
            contraEl.textContent = '暫無顯著逆勢突圍板塊';
            contraEl.onclick = null;
        }
    }

    const bullPct = sectors.length > 0 ? Math.round((bullCount / sectors.length) * 100) : 50;
    const bearPct = 100 - bullPct;
    const sFill = document.getElementById('sentiment-fill');
    const sBull = document.getElementById('sentiment-bull');
    const sBear = document.getElementById('sentiment-bear');
    if (sFill) sFill.style.width = `${bullPct}%`;
    if (sBull) sBull.textContent = `看多 ${bullPct}%`;
    if (sBear) sBear.textContent = `${bearPct}% 看空`;
}

function filterTideState(stateKey) {
    tideState.activeFilterState = stateKey;
    ['all', 'rising', 'rotating', 'watching', 'ebbing'].forEach(k => {
        const card = document.getElementById(`sc-${k}`);
        if (card) {
            if (stateKey === null && k === 'all') card.classList.add('active-filter');
            else if (stateKey === k) card.classList.add('active-filter');
            else card.classList.remove('active-filter');
        }
    });
    renderTideTable();
}

function handleTideSearch(val) {
    tideState.searchQuery = (val || '').trim().toLowerCase();
    renderTideTable();
}

function renderTideTable() {
    const tableBody = document.getElementById('tide-table-body');
    const totalEl = document.getElementById('tide-total-sectors');
    if (!tableBody) return;

    let sectors = tideState.sectors || [];

    if (tideState.activeFilterState) {
        sectors = sectors.filter(s => getTideState(s.net_5d_yi, s.net_1d_yi).key === tideState.activeFilterState);
    }

    if (tideState.searchQuery) {
        sectors = sectors.filter(s => {
            if (s.name.toLowerCase().includes(tideState.searchQuery)) return true;
            if (s.stocks && s.stocks.some(code => code.includes(tideState.searchQuery))) return true;
            return false;
        });
    }

    if (totalEl) totalEl.textContent = `共 ${sectors.length} / ${tideState.sectors.length} 個板塊`;

    if (sectors.length === 0) {
        tableBody.innerHTML = '<tr><td colspan="8" style="text-align:center;padding:32px;color:var(--text-dim);">查無符合條件的板塊數據</td></tr>';
        return;
    }

    tableBody.innerHTML = '';
    sectors.forEach((s, idx) => {
        const tr = document.createElement('tr');
        if (tideState.selectedSector && tideState.selectedSector.name === s.name) {
            tr.classList.add('selected-row');
        }

        const st = getTideState(s.net_5d_yi, s.net_1d_yi);
        const sign5 = s.net_5d_yi >= 0 ? '+' : '';
        const sign1 = s.net_1d_yi >= 0 ? '+' : '';
        const signChg = s.chg_5d >= 0 ? '+' : '';

        let chipsHtml = '';
        if (s.stocks && s.stocks.length > 0) {
            const displayStocks = s.stocks.slice(0, 6);
            chipsHtml = displayStocks.map(code =>
                `<span class="tide-mini-chip" onclick="event.stopPropagation(); selectTideStock('${code}')" title="點擊研報 ${code}">${code}</span>`
            ).join('');
            if (s.stocks.length > 6) {
                chipsHtml += `<span style="font-size:0.65rem;color:var(--text-dim);margin-left:4px;">+${s.stocks.length - 6}檔</span>`;
            }
        } else {
            chipsHtml = '<span style="font-size:0.68rem;color:var(--text-dim);">無</span>';
        }

        tr.innerHTML = `
            <td style="text-align:center;font-family:var(--font-mono);font-weight:700;color:var(--text-dim);">${idx + 1}</td>
            <td>
                <span class="tide-sec-name">
                    <span class="tide-sec-dot" style="background:${s.color};"></span>
                    ${s.name}
                </span>
            </td>
            <td style="text-align:center;">
                <span class="sli-tag ${st.key}">${st.label}</span>
            </td>
            <td style="text-align:right;font-family:var(--font-mono);font-weight:800;" class="${s.net_5d_yi >= 0 ? 'text-green' : 'text-red'}">
                ${sign5}${s.net_5d_yi.toFixed(1)} 億
            </td>
            <td style="text-align:right;font-family:var(--font-mono);font-weight:700;" class="${s.net_1d_yi >= 0 ? 'text-green' : 'text-red'}">
                ${sign1}${s.net_1d_yi.toFixed(1)} 億
            </td>
            <td style="text-align:right;font-family:var(--font-mono);color:var(--text-main);">
                ${s.net_20d_yi.toFixed(1)} 億
            </td>
            <td style="text-align:right;font-family:var(--font-mono);font-weight:700;" class="${s.chg_5d >= 0 ? 'text-green' : 'text-red'}">
                ${signChg}${s.chg_5d.toFixed(2)}%
            </td>
            <td>
                <div class="tide-table-chips">${chipsHtml}</div>
            </td>
        `;

        tr.addEventListener('click', () => selectTideSector(s));
        tableBody.appendChild(tr);
    });
}

function selectTideSector(s) {
    if (tideState.selectedSector === s) {
        clearSelectedSector();
        return;
    }
    tideState.selectedSector = s;
    const box = document.getElementById('selected-sector-box');
    const nameEl = document.getElementById('sel-sector-name');
    const tagEl = document.getElementById('sel-sector-tag');
    const statsEl = document.getElementById('sel-stats-row');
    const chipsEl = document.getElementById('sel-stocks-chips');

    if (box && nameEl && tagEl && statsEl && chipsEl) {
        const st = getTideState(s.net_5d_yi, s.net_1d_yi);
        nameEl.textContent = s.name;
        tagEl.className = `sel-tag sli-tag ${st.key}`;
        tagEl.textContent = st.label;

        statsEl.innerHTML = `
            近5日淨買超：<strong class="${s.net_5d_yi >= 0 ? 'text-green' : 'text-red'}">${s.net_5d_yi >= 0 ? '+' : ''}${s.net_5d_yi.toFixed(1)} 億</strong>
            今日單日動能：<strong class="${s.net_1d_yi >= 0 ? 'text-green' : 'text-red'}">${s.net_1d_yi >= 0 ? '+' : ''}${s.net_1d_yi.toFixed(1)} 億</strong>
            近20日總量：<strong style="color:var(--text-main);">${s.net_20d_yi.toFixed(1)} 億</strong>
            5日漲跌幅：<strong class="${s.chg_5d >= 0 ? 'text-green' : 'text-red'}">${s.chg_5d >= 0 ? '+' : ''}${s.chg_5d.toFixed(2)}%</strong>
        `;

        chipsEl.innerHTML = '';
        if (s.stocks && s.stocks.length > 0) {
            s.stocks.forEach(code => {
                const chip = document.createElement('div');
                chip.className = 'stock-chip';
                chip.innerHTML = `<span class="chip-code">${code}</span><span class="chip-arrow">↗ 研報</span>`;
                chip.title = `點擊查看 ${code} 即時報價、五檔委託與 DCF 估值`;
                chip.addEventListener('click', (e) => {
                    e.stopPropagation();
                    selectTideStock(code);
                });
                chipsEl.appendChild(chip);
            });
        } else {
            chipsEl.innerHTML = '<span style="font-size:0.75rem;color:var(--text-dim);">此板塊暫無詳細成分股代碼</span>';
        }
        box.style.display = 'flex';
    }

    const tableBody = document.getElementById('tide-table-body');
    if (tableBody) {
        Array.from(tableBody.children).forEach(row => {
            const secName = row.querySelector('.tide-sec-name');
            if (secName && secName.textContent.trim() === s.name) row.classList.add('selected-row');
            else row.classList.remove('selected-row');
        });
    }
}

function clearSelectedSector() {
    tideState.selectedSector = null;
    const box = document.getElementById('selected-sector-box');
    if (box) box.style.display = 'none';
    const tableBody = document.getElementById('tide-table-body');
    if (tableBody) {
        Array.from(tableBody.children).forEach(row => row.classList.remove('selected-row'));
    }
}

function selectTideStock(code) {
    switchTab('quote');
    const input = document.getElementById('quote-search-input');
    if (input) input.value = code;
    loadQuickQuote(code);
    showToast(`已切換至個股研報：${code}`, 'info');
}

async function initTideTab() {
    if (!tideState.initialized) {
        tideState.initialized = true;
        await loadTideData();
    }
}

window.handleTideSearch = handleTideSearch;
window.filterTideState = filterTideState;
window.clearSelectedSector = clearSelectedSector;
window.selectTideStock = selectTideStock;
window.initTideTab = initTideTab;
window.loadTideData = loadTideData;

// ─────────────────────────────────────────────────────────────────────────────
// TAB 4: QUOTE, AUTOCOMPLETE & 5-DEPTH ORDER BOOK
// ─────────────────────────────────────────────────────────────────────────────
function initAutocomplete() {
    const input = document.getElementById('quote-search-input');
    const dropdown = document.getElementById('search-dropdown');
    let debounceTimer = null;

    input.addEventListener('input', () => {
        clearTimeout(debounceTimer);
        const q = input.value.trim();
        if (!q) {
            dropdown.classList.remove('open');
            return;
        }

        debounceTimer = setTimeout(async () => {
            try {
                const res = await fetch(`/api/tw/search?q=${encodeURIComponent(q)}`);
                const json = await res.json();
                if (json.success && json.results && json.results.length > 0) {
                    dropdown.innerHTML = '';
                    json.results.forEach(item => {
                        const div = document.createElement('div');
                        div.className = 'dropdown-item';
                        div.innerHTML = `
                            <div class="dd-left">
                                <span class="dd-code">${item.code}</span>
                                <span class="dd-name">${item.name}</span>
                            </div>
                            <span class="dd-market">${item.market === 'TPEx' ? '上櫃' : '上市'}</span>
                        `;
                        div.addEventListener('click', () => {
                            input.value = `${item.code} ${item.name}`;
                            dropdown.classList.remove('open');
                            loadQuickQuote(item.code);
                        });
                        dropdown.appendChild(div);
                    });
                    dropdown.classList.add('open');
                } else {
                    dropdown.classList.remove('open');
                }
            } catch (e) {
                dropdown.classList.remove('open');
            }
        }, 150);
    });

    input.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') {
            dropdown.classList.remove('open');
            searchStockQuote();
        }
    });

    document.addEventListener('click', (e) => {
        if (!input.contains(e.target) && !dropdown.contains(e.target)) {
            dropdown.classList.remove('open');
        }
    });
}

async function searchStockQuote() {
    const input = document.getElementById('quote-search-input');
    const symbol = input.value.trim();
    if (symbol) {
        loadQuickQuote(symbol);
    }
}

async function loadQuickQuote(symbol) {
    state.currentQuoteSymbol = symbol;
    const input = document.getElementById('quote-search-input');
    if (input) input.value = symbol;

    document.querySelectorAll('.ticker-pill').forEach(pill => {
        pill.classList.toggle('active', pill.textContent.includes(symbol));
    });

    try {
        const res = await fetch(`/api/quote?symbol=${encodeURIComponent(symbol)}`);
        const json = await res.json();

        if (json.success && json.data) {
            const q = json.data;
            state.currentQuoteData = q;

            // Fill Hero
            document.getElementById('q-name').textContent = q.name || q.symbol;

            const isTW = q.market === 'TW';
            const suffix = q.market_type === 'TPEx' ? '.TWO' : '.TW';
            document.getElementById('q-symbol').textContent = isTW ? `${q.symbol}${suffix}` : q.symbol;

            const mktPill = document.getElementById('q-market-type');
            if (mktPill) {
                mktPill.textContent = q.market_type === 'TPEx' ? 'TPEx 上櫃' : (q.market_type === 'TWSE' ? 'TWSE 上市' : 'US 美股');
            }

            document.getElementById('q-price').textContent = `$${formatNumber(q.price, 2)}`;

            const chgBadge = document.getElementById('q-change-badge');
            const isUp = (q.change || 0) >= 0;
            const sign = isUp ? '+' : '';
            chgBadge.textContent = `${sign}${formatNumber(q.change, 2)} (${sign}${formatNumber(q.change_pct, 2)}%)`;
            chgBadge.className = `change-tag-large ${isUp ? 'text-green' : 'text-red'}`;
            chgBadge.style.background = isUp ? 'var(--color-up-bg)' : 'var(--color-down-bg)';

            // Fill Metrics
            document.getElementById('q-prev').textContent = formatNumber(q.prev_close, 2);
            document.getElementById('q-open').textContent = formatNumber(q.open, 2);
            document.getElementById('q-high').textContent = formatNumber(q.high, 2);
            document.getElementById('q-low').textContent = formatNumber(q.low, 2);
            document.getElementById('q-vol').textContent = `${formatNumber(q.volume)} 張`;
            document.getElementById('q-pe').textContent = q.pe || '--';
            document.getElementById('q-mktcap').textContent = q.market_cap || '--';
            document.getElementById('q-52range').textContent = `${formatNumber(q.low_52w, 1)} ~ ${formatNumber(q.high_52w, 1)}`;

            // Render 5-Depth Order Book
            renderOrderBook(q.order_book);

            // Update Favorite Star Button
            updateFavoriteButtonState(q.symbol);

            // Fill DCF Valuation & 5x5 Sensitivity Matrix
            renderDCFValuation(q.dcf, q.price);

            // Render AI Decision & Action Price Card
            renderStockDecision(q.decision, q.price);

            loadHistoricalChart(symbol, state.chartPeriod);
            loadQuantBacktest(symbol, state.quantStrategy, state.quantPeriod);
            loadCompsAnalysis(q.symbol || symbol);
        } else {
            showToast(`無法查詢標的「${symbol}」：${json.message || '查無資料'}`, 'error');
        }
    } catch (e) {
        console.error("Error loading quote:", e);
        showToast(`查詢標的「${symbol}」失敗`, 'error');
    }
}

function renderOrderBook(ob) {
    const bidsList = document.getElementById('bids-list');
    const asksList = document.getElementById('asks-list');
    const totBidEl = document.getElementById('total-bid-vol');
    const totAskEl = document.getElementById('total-ask-vol');
    const bidBar = document.getElementById('power-bar-bid');
    const askBar = document.getElementById('power-bar-ask');
    const bidRatioText = document.getElementById('bid-ratio-text');
    const askRatioText = document.getElementById('ask-ratio-text');

    if (!bidsList || !asksList) return;

    if (!ob || (!ob.bids.length && !ob.asks.length)) {
        bidsList.innerHTML = '<div class="depth-row"><span>暫無五檔數據</span><span>--</span></div>';
        asksList.innerHTML = '<div class="depth-row"><span>暫無五檔數據</span><span>--</span></div>';
        return;
    }

    const maxVol = Math.max(
        ...ob.bids.map(b => b.volume),
        ...ob.asks.map(a => a.volume),
        1
    );

    // Render Bids (買一至買五)
    bidsList.innerHTML = '';
    ob.bids.forEach((b, i) => {
        const pct = Math.min(100, Math.round((b.volume / maxVol) * 100));
        const row = document.createElement('div');
        row.className = 'depth-row';
        row.innerHTML = `
            <div class="depth-bg" style="width: ${pct}%;"></div>
            <span class="text-green">$${formatNumber(b.price, 2)}</span>
            <span>${b.volume} 張</span>
        `;
        bidsList.appendChild(row);
    });

    // Render Asks (賣一至賣五)
    asksList.innerHTML = '';
    ob.asks.forEach((a, i) => {
        const pct = Math.min(100, Math.round((a.volume / maxVol) * 100));
        const row = document.createElement('div');
        row.className = 'depth-row';
        row.innerHTML = `
            <div class="depth-bg" style="width: ${pct}%;"></div>
            <span class="text-red">$${formatNumber(a.price, 2)}</span>
            <span>${a.volume} 張</span>
        `;
        asksList.appendChild(row);
    });

    // Totals & Power Ratio Bar
    const totBid = ob.total_bid_vol || 0;
    const totAsk = ob.total_ask_vol || 0;
    totBidEl.textContent = `${formatNumber(totBid)} 張`;
    totAskEl.textContent = `${formatNumber(totAsk)} 張`;

    const total = totBid + totAsk;
    if (total > 0) {
        const bidRatio = Math.round((totBid / total) * 100);
        const askRatio = 100 - bidRatio;
        bidBar.style.width = `${bidRatio}%`;
        askBar.style.width = `${askRatio}%`;
        bidRatioText.textContent = `買盤 ${bidRatio}%`;
        askRatioText.textContent = `賣盤 ${askRatio}%`;
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// AI MULTI-FACTOR BUY/SELL DECISION & ACTION PRICE GUIDANCE
// ─────────────────────────────────────────────────────────────────────────────
function renderStockDecision(dec, currentPrice) {
    const card = document.getElementById('stock-decision-card');
    if (!card) return;

    if (!dec || !dec.available) {
        const badge = document.getElementById('dec-rating-badge');
        if (badge) {
            badge.textContent = '數據演算中';
            badge.className = 'decision-badge badge-neutral';
        }
        const sNum = document.getElementById('dec-score-num');
        if (sNum) sNum.textContent = '--';
        const sFill = document.getElementById('dec-score-fill');
        if (sFill) sFill.style.width = '50%';
        const actPlan = document.getElementById('dec-action-plan');
        if (actPlan) actPlan.textContent = dec?.note || '正在取得量價與指標數據進行多因子演算...';

        ['dec-entry-price', 'dec-target-price', 'dec-target-pct', 'dec-stop-price', 'dec-stop-pct', 'dec-rr-ratio'].forEach(id => {
            const el = document.getElementById(id);
            if (el) el.textContent = '--';
        });
        return;
    }

    // 1. Badge & Score
    const badge = document.getElementById('dec-rating-badge');
    if (badge) {
        badge.textContent = dec.rating_label || '中性觀望';
        badge.className = `decision-badge ${dec.badge_class || 'badge-hold'}`;
    }

    const scoreNum = document.getElementById('dec-score-num');
    const scoreFill = document.getElementById('dec-score-fill');
    if (scoreNum) scoreNum.textContent = dec.score || 50;
    if (scoreFill) {
        const sc = dec.score || 50;
        scoreFill.style.width = `${sc}%`;
        if (sc >= 65) {
            scoreFill.style.background = 'linear-gradient(90deg, #10b981, #059669)';
        } else if (sc >= 42) {
            scoreFill.style.background = 'linear-gradient(90deg, #f59e0b, #d97706)';
        } else {
            scoreFill.style.background = 'linear-gradient(90deg, #ef4444, #dc2626)';
        }
    }

    // 2. Action Plan
    const actionPlanEl = document.getElementById('dec-action-plan');
    const actionBox = document.getElementById('dec-action-box');
    if (actionPlanEl) actionPlanEl.textContent = dec.action_plan || '';
    if (actionBox) {
        if (dec.score >= 65) {
            actionBox.style.background = 'rgba(34, 197, 94, 0.08)';
            actionBox.style.borderColor = 'rgba(34, 197, 94, 0.35)';
        } else if (dec.score <= 35) {
            actionBox.style.background = 'rgba(239, 68, 68, 0.08)';
            actionBox.style.borderColor = 'rgba(239, 68, 68, 0.35)';
        } else {
            actionBox.style.background = 'rgba(234, 179, 8, 0.08)';
            actionBox.style.borderColor = 'rgba(234, 179, 8, 0.35)';
        }
    }

    // 3. 4 Key Prices (建議進場、目標停利、紀律停損、風報比)
    const entryEl = document.getElementById('dec-entry-price');
    const targetEl = document.getElementById('dec-target-price');
    const targetPctEl = document.getElementById('dec-target-pct');
    const stopEl = document.getElementById('dec-stop-price');
    const stopPctEl = document.getElementById('dec-stop-pct');
    const rrRatioEl = document.getElementById('dec-rr-ratio');
    const rrEvalEl = document.getElementById('dec-rr-eval');

    if (entryEl) entryEl.textContent = `$${formatNumber(dec.suggested_entry, 1)}`;
    if (targetEl) targetEl.textContent = `$${formatNumber(dec.take_profit, 1)}`;
    if (targetPctEl) targetPctEl.textContent = `+${dec.potential_gain_pct}%`;
    if (stopEl) stopEl.textContent = `$${formatNumber(dec.stop_loss, 1)}`;
    if (stopPctEl) stopPctEl.textContent = `${dec.potential_loss_pct}%`;
    if (rrRatioEl) rrRatioEl.textContent = dec.risk_reward_ratio || '1 : 2.0';
    if (rrEvalEl) {
        const parts = (dec.risk_reward_ratio || '').split(':');
        const ratio = parts.length > 1 ? parseFloat(parts[1]) : 2.0;
        if (ratio >= 2.5) {
            rrEvalEl.textContent = '盈虧比極佳';
            rrEvalEl.className = 'quad-sub text-green';
        } else if (ratio >= 1.8) {
            rrEvalEl.textContent = '盈虧比合宜';
            rrEvalEl.className = 'quad-sub text-cyan';
        } else {
            rrEvalEl.textContent = '盈虧比偏低';
            rrEvalEl.className = 'quad-sub text-orange';
        }
    }

    // 4. Factor Scores
    const f = dec.factors || {};
    const fTrend = document.getElementById('dec-factor-trend');
    const sTrend = document.getElementById('dec-score-trend');
    const fMom = document.getElementById('dec-factor-momentum');
    const sMom = document.getElementById('dec-score-momentum');
    const fMacd = document.getElementById('dec-factor-macd');
    const sMacd = document.getElementById('dec-score-macd');
    const fVal = document.getElementById('dec-factor-valuation');
    const sVal = document.getElementById('dec-score-valuation');

    if (fTrend) fTrend.style.width = `${f.trend || 50}%`;
    if (sTrend) sTrend.textContent = `${f.trend || 50}分`;
    if (fMom) fMom.style.width = `${f.momentum || 50}%`;
    if (sMom) sMom.textContent = `${f.momentum || 50}分`;
    if (fMacd) fMacd.style.width = `${f.macd || 50}%`;
    if (sMacd) sMacd.textContent = `${f.macd || 50}分`;
    if (fVal) fVal.style.width = `${f.valuation || 50}%`;
    if (sVal) sVal.textContent = `${f.valuation || 50}分`;

    // 5. Reasons Bullets
    const reasonsList = document.getElementById('dec-reasons-list');
    if (reasonsList) {
        if (dec.reasons && dec.reasons.length > 0) {
            reasonsList.innerHTML = dec.reasons.map(r => `<li>${r}</li>`).join('');
        } else {
            reasonsList.innerHTML = '<li>指標與均線綜合量化完成</li>';
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// FAVORITES (WATCHLIST) CONTROLLER
// ─────────────────────────────────────────────────────────────────────────────
function updateFavoriteButtonState(symbol) {
    const btn = document.getElementById('btn-toggle-fav');
    const icon = document.getElementById('fav-icon');
    const text = document.getElementById('fav-text');
    if (!btn) return;

    const isFav = state.favorites.includes(symbol);
    btn.classList.toggle('active', isFav);
    icon.textContent = isFav ? '★' : '⭐';
    text.textContent = isFav ? '已在自選' : '加入自選';

    // Update nav badge
    const badge = document.getElementById('nav-fav-badge');
    if (badge) badge.textContent = state.favorites.length;
}

function toggleCurrentFavorite() {
    if (!state.currentQuoteData) return;
    const sym = state.currentQuoteData.symbol;
    const idx = state.favorites.indexOf(sym);

    if (idx >= 0) {
        state.favorites.splice(idx, 1);
        showToast(`已自選清單移除「${state.currentQuoteData.name || sym}」`, 'info');
    } else {
        state.favorites.push(sym);
        showToast(`已將「${state.currentQuoteData.name || sym}」加入自選股！`, 'success');
    }

    localStorage.setItem('tw_favorites', JSON.stringify(state.favorites));
    updateFavoriteButtonState(sym);
}

async function renderWatchlistTable() {
    const container = document.getElementById('watchlist-table-container');
    const countEl = document.getElementById('watchlist-count-text');
    if (!container) return;

    if (countEl) countEl.textContent = `共 ${state.favorites.length} 檔自選標的`;

    if (state.favorites.length === 0) {
        container.innerHTML = '<div class="loading-state">目前自選清單為空，請在「個股五檔與估值研報」頁面搜尋後點擊「⭐ 加入自選」！</div>';
        return;
    }

    container.innerHTML = '<div class="loading-state">載入自選股最新即時報價中...</div>';

    try {
        const rows = await Promise.all(
            state.favorites.map(async (sym) => {
                const res = await fetch(`/api/quote?symbol=${encodeURIComponent(sym)}`);
                const json = await res.json();
                return json.success ? json.data : null;
            })
        );

        container.innerHTML = '';
        rows.filter(Boolean).forEach(q => {
            const row = document.createElement('div');
            row.className = 'data-row trending-row';
            row.style.cursor = 'pointer';

            const isUp = (q.change || 0) >= 0;
            const sign = isUp ? '+' : '';

            row.innerHTML = `
                <span class="col-rank">★</span>
                <div class="col-stock-info">
                    <span class="col-symbol">${q.symbol}</span>
                    <span class="col-name">${q.name}</span>
                </div>
                <span class="col-price">$${formatNumber(q.price, 2)}</span>
                <span class="col-change ${isUp ? 'up' : 'down'}">${sign}${formatNumber(q.change_pct, 2)}%</span>
                <span class="col-value">${formatNumber(q.volume)} 張</span>
                <button class="btn-mini-alert" title="以此股建立到價警報">🔔</button>
            `;

            row.querySelector('.btn-mini-alert').addEventListener('click', (e) => {
                e.stopPropagation();
                openNewAlertModal({ symbol: q.symbol, name: q.name, price: q.price });
            });

            row.addEventListener('click', () => {
                switchTab('quote');
                loadQuickQuote(q.symbol);
            });

            container.appendChild(row);
        });
    } catch (e) {
        container.innerHTML = '<div class="data-row text-red">載入自選股行情失敗</div>';
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// HISTORICAL CANVAS CHART
// ─────────────────────────────────────────────────────────────────────────────
async function changeChartPeriod(period, btn) {
    state.chartPeriod = period;
    document.querySelectorAll('#chart-period-btns .btn-period').forEach(b => b.classList.remove('active'));
    if (btn) btn.classList.add('active');
    loadHistoricalChart(state.currentQuoteSymbol, period);
}

// ─────────────────────────────────────────────────────────────────────────────
// QUANT LAB & ALPHA STRATEGY BACKTESTING (INTEGRATED FROM QUAN SYSTEM)
// ─────────────────────────────────────────────────────────────────────────────
async function loadQuantBacktest(symbol, strategy, period) {
    if (!symbol) symbol = state.currentQuoteSymbol || '2330';
    if (!strategy) strategy = state.quantStrategy || 'ma_cross';
    if (!period) period = state.quantPeriod || '1y';

    const pillEl = document.getElementById('quant-signal-pill');
    const reasonEl = document.getElementById('quant-signal-reason');
    const tbody = document.getElementById('quant-trades-tbody');
    const retEl = document.getElementById('kpi-total-return');
    const bmkEl = document.getElementById('kpi-benchmark-return');
    const winRateEl = document.getElementById('kpi-win-rate');
    const winLossEl = document.getElementById('kpi-win-loss-count');
    const pfEl = document.getElementById('kpi-profit-factor');
    const mddEl = document.getElementById('kpi-mdd');
    const sharpeEl = document.getElementById('kpi-sharpe');
    const countBadge = document.getElementById('trades-count-badge');
    const patternsWrap = document.getElementById('quant-patterns-wrap');
    const supEl = document.getElementById('quant-support-val');
    const resEl = document.getElementById('quant-resistance-val');
    const selectEl = document.getElementById('quant-strategy-select');

    if (selectEl && selectEl.value !== strategy) {
        selectEl.value = strategy;
    }

    if (pillEl) {
        pillEl.textContent = '計算演算中...';
        pillEl.className = 'quant-signal-pill badge-neutral';
    }
    if (reasonEl) reasonEl.textContent = `正在演算「${strategy}」策略歷史指標與台股扣稅費回測...`;

    try {
        const url = `/api/quant/backtest?symbol=${encodeURIComponent(symbol)}&strategy=${encodeURIComponent(strategy)}&period=${encodeURIComponent(period)}`;
        const res = await fetch(url);
        const data = await res.json();

        if (data.success) {
            state.currentQuantData = data;
            const m = data.metrics || {};
            const sig = data.current_signal || {};

            // 1. Signal Pill
            if (pillEl) {
                pillEl.textContent = sig.label || sig.action;
                pillEl.className = `quant-signal-pill ${sig.badge_class || 'badge-neutral'}`;
            }

            // 2. Reason & Indicators
            if (reasonEl) {
                reasonEl.textContent = sig.reason || '策略指標計算完成';
            }

            // 3. Support & Resistance
            if (sig.indicators) {
                if (supEl) supEl.textContent = `$${formatNumber(sig.indicators.support, 1)}`;
                if (resEl) resEl.textContent = `$${formatNumber(sig.indicators.resistance, 1)}`;
            }

            // 4. Candlestick Patterns
            if (patternsWrap) {
                if (data.patterns && data.patterns.length > 0) {
                    patternsWrap.innerHTML = data.patterns.map(p => `
                        <span class="pattern-pill ${p.sentiment}">
                            ${p.sentiment === 'bullish' ? '🟢' : (p.sentiment === 'bearish' ? '🔴' : '🟡')}
                            <strong>${p.date}</strong> ${p.name} - ${p.desc}
                        </span>
                    `).join('');
                } else {
                    patternsWrap.innerHTML = '<span class="text-muted" style="font-size: 0.75rem;">※ 近 5 日無顯著反轉 K 線型態，持續依循主策略波段訊號。</span>';
                }
            }

            // 5. 5 Key KPI Metrics
            if (retEl) {
                const isPos = (m.total_return_pct || 0) >= 0;
                retEl.textContent = `${isPos ? '+' : ''}${formatNumber(m.total_return_pct, 2)}%`;
                retEl.className = `kpi-value ${isPos ? 'text-green' : 'text-red'}`;
            }
            if (bmkEl) {
                const bmkPos = (m.benchmark_return_pct || 0) >= 0;
                bmkEl.textContent = `買進持有: ${bmkPos ? '+' : ''}${formatNumber(m.benchmark_return_pct, 2)}%`;
            }
            if (winRateEl) {
                winRateEl.textContent = `${formatNumber(m.win_rate_pct, 1)}%`;
            }
            if (winLossEl) {
                winLossEl.textContent = `${m.win_trades || 0} 勝 / ${m.loss_trades || 0} 敗 (共 ${m.total_trades || 0} 筆)`;
            }
            if (pfEl) {
                pfEl.textContent = formatNumber(m.profit_factor, 2);
                pfEl.className = `kpi-value ${m.profit_factor >= 1.5 ? 'text-green' : (m.profit_factor >= 1.0 ? 'text-cyan' : 'text-red')}`;
            }
            if (mddEl) {
                mddEl.textContent = `${formatNumber(m.max_drawdown_pct, 2)}%`;
            }
            if (sharpeEl) {
                sharpeEl.textContent = formatNumber(m.sharpe_ratio, 2);
            }
            if (countBadge) {
                countBadge.textContent = `${m.total_trades || 0} 筆交易紀錄`;
            }

            // 6. Trade History Table
            if (tbody) {
                if (data.trades && data.trades.length > 0) {
                    tbody.innerHTML = data.trades.map(t => {
                        const isWin = (t.profit || 0) >= 0;
                        const sign = isWin ? '+' : '';
                        return `
                            <tr>
                                <td>${t.entry_date}</td>
                                <td>$${formatNumber(t.entry_price, 2)}</td>
                                <td>${t.exit_date}</td>
                                <td>$${formatNumber(t.exit_price, 2)}</td>
                                <td>${formatNumber(t.shares)} 股</td>
                                <td class="${isWin ? 'text-green' : 'text-red'} font-bold">${sign}${formatNumber(t.return_pct, 2)}%</td>
                                <td class="${isWin ? 'text-green' : 'text-red'} font-bold">${sign}$${formatNumber(t.profit, 0)}</td>
                                <td class="text-muted">${t.reason || '策略平倉'}</td>
                            </tr>
                        `;
                    }).join('');
                } else {
                    tbody.innerHTML = `<tr><td colspan="8" class="text-center text-muted">在 ${period} 期間內未觸發完整進出場交易訊號</td></tr>`;
                }
            }

        } else {
            if (pillEl) {
                pillEl.textContent = '無可用信號';
                pillEl.className = 'quant-signal-pill badge-neutral';
            }
            if (reasonEl) reasonEl.textContent = data.message || '量化回測數據載入失敗';
            if (tbody) tbody.innerHTML = `<tr><td colspan="8" class="text-center text-red">${data.message || '無數據'}</td></tr>`;
        }
    } catch (e) {
        console.error("Error loading quant backtest:", e);
        if (reasonEl) reasonEl.textContent = '量化回測服務連線異常，請稍後重試';
    }
}

function onQuantStrategyChange(strategy) {
    state.quantStrategy = strategy;
    loadQuantBacktest(state.currentQuoteSymbol, state.quantStrategy, state.quantPeriod);
}

function changeQuantPeriod(period, btn) {
    state.quantPeriod = period;
    document.querySelectorAll('#quant-period-btns .btn-period').forEach(b => b.classList.remove('active'));
    if (btn) btn.classList.add('active');
    loadQuantBacktest(state.currentQuoteSymbol, state.quantStrategy, state.quantPeriod);
}

function triggerQuantBacktest() {
    const sel = document.getElementById('quant-strategy-select');
    if (sel) state.quantStrategy = sel.value;
    loadQuantBacktest(state.currentQuoteSymbol, state.quantStrategy, state.quantPeriod);
}

async function loadHistoricalChart(symbol, period) {
    try {
        const res = await fetch(`/api/history?symbol=${encodeURIComponent(symbol)}&period=${period}`);
        const json = await res.json();
        if (json.success && json.data) {
            state.chartHistory = json.data;
            renderCanvasChart(json.data);
        }
    } catch (e) {
        console.error("Failed to load chart history:", e);
    }
}

function renderCanvasChart(data) {
    const canvas = document.getElementById('stock-canvas');
    if (!canvas || !data || data.length === 0) return;

    const dpr = window.devicePixelRatio || 1;
    const rect = canvas.getBoundingClientRect();
    canvas.width = rect.width * dpr;
    canvas.height = rect.height * dpr;

    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);

    const width = rect.width;
    const height = rect.height;
    const padding = { top: 20, right: 60, bottom: 40, left: 20 };

    ctx.clearRect(0, 0, width, height);

    const closes = data.map(d => d.close);
    const minVal = Math.min(...closes) * 0.98;
    const maxVal = Math.max(...closes) * 1.02;
    const valRange = maxVal - minVal;

    const chartW = width - padding.left - padding.right;
    const chartH = height - padding.top - padding.bottom;

    const gridCount = 5;
    ctx.strokeStyle = 'rgba(24, 23, 21, 0.08)';
    ctx.lineWidth = 1;
    ctx.fillStyle = '#57534c';
    ctx.font = '10px "JetBrains Mono", monospace';
    ctx.textAlign = 'left';

    for (let i = 0; i <= gridCount; i++) {
        const y = padding.top + (chartH / gridCount) * i;
        const val = maxVal - (valRange / gridCount) * i;

        ctx.beginPath();
        ctx.moveTo(padding.left, y);
        ctx.lineTo(width - padding.right, y);
        ctx.stroke();

        ctx.fillText(`$${val.toFixed(1)}`, width - padding.right + 8, y + 3);
    }

    const points = data.map((d, i) => {
        const x = padding.left + (chartW / (data.length - 1)) * i;
        const y = padding.top + chartH - ((d.close - minVal) / valRange) * chartH;
        return { x, y, date: d.date, close: d.close };
    });

    const gradient = ctx.createLinearGradient(0, padding.top, 0, height - padding.bottom);
    const isUpTrend = data[data.length - 1].close >= data[0].close;
    const primaryColor = isUpTrend ? '#1d7a4a' : '#b83b3b';

    gradient.addColorStop(0, isUpTrend ? 'rgba(29, 122, 74, 0.14)' : 'rgba(184, 59, 59, 0.14)');
    gradient.addColorStop(1, 'rgba(245, 243, 238, 0)');

    ctx.beginPath();
    ctx.moveTo(points[0].x, height - padding.bottom);
    points.forEach(p => ctx.lineTo(p.x, p.y));
    ctx.lineTo(points[points.length - 1].x, height - padding.bottom);
    ctx.closePath();
    ctx.fillStyle = gradient;
    ctx.fill();

    ctx.beginPath();
    ctx.moveTo(points[0].x, points[0].y);
    points.forEach(p => ctx.lineTo(p.x, p.y));
    ctx.strokeStyle = primaryColor;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = '#57534c';
    ctx.textAlign = 'center';
    const labelStep = Math.max(1, Math.floor(data.length / 6));
    for (let i = 0; i < data.length; i += labelStep) {
        ctx.fillText(data[i].date, points[i].x, height - padding.bottom + 18);
    }

    setupCanvasTooltip(canvas, points, padding);
}

function setupCanvasTooltip(canvas, points, padding) {
    const tooltip = document.getElementById('chart-tooltip');
    if (!tooltip) return;

    canvas.onmousemove = (e) => {
        const rect = canvas.getBoundingClientRect();
        const mouseX = e.clientX - rect.left;

        let nearest = points[0];
        let minDist = Infinity;
        points.forEach(p => {
            const dist = Math.abs(p.x - mouseX);
            if (dist < minDist) {
                minDist = dist;
                nearest = p;
            }
        });

        if (minDist < 40) {
            tooltip.style.display = 'block';
            tooltip.style.left = `${nearest.x + 10}px`;
            tooltip.style.top = `${nearest.y - 30}px`;
            tooltip.innerHTML = `<div>${nearest.date}</div><div style="font-weight:bold;color:var(--accent-amber);">$${nearest.close.toFixed(2)}</div>`;
        } else {
            tooltip.style.display = 'none';
        }
    };

    canvas.onmouseleave = () => {
        tooltip.style.display = 'none';
    };
}

function openAlertModalForCurrent() {
    if (!state.currentQuoteData) return;
    openNewAlertModal({
        symbol: state.currentQuoteData.symbol,
        name: state.currentQuoteData.name,
        price: state.currentQuoteData.price
    });
}

// ─────────────────────────────────────────────────────────────────────────────
// TAB 6: STOCK NOTIFIER & ALERTS CONTROLLER
// ─────────────────────────────────────────────────────────────────────────────
async function loadAlerts() {
    const container = document.getElementById('alerts-table-container');
    try {
        const res = await fetch('/api/alerts');
        const json = await res.json();

        if (json.success) {
            state.alerts = json.alerts || [];

            const navBadge = document.getElementById('nav-alert-badge');
            if (navBadge) navBadge.textContent = state.alerts.length;

            const emailEl = document.getElementById('alert-cfg-email');
            const statusEl = document.getElementById('alert-cfg-status');
            const mktTitleEl = document.getElementById('alert-mkt-title');
            const mktReasonEl = document.getElementById('alert-mkt-reason');
            const totalCountEl = document.getElementById('alert-total-count');
            const intervalEl = document.getElementById('alert-interval-title');

            if (emailEl) emailEl.textContent = json.receiver_email || '未設定';
            if (statusEl) {
                statusEl.textContent = json.email_configured ? '✓ Gmail SMTP SSL 授權已就緒' : '⚠️ 請於 .env 填寫 Gmail 帳密';
                statusEl.className = json.email_configured ? 'overview-desc text-green' : 'overview-desc text-red';
            }

            if (json.market) {
                state.marketStatus = json.market;
                updateMarketHeaderBadge(json.market);
                if (mktTitleEl) mktTitleEl.textContent = json.market.is_open ? '開市交易中' : '目前休市';
                if (mktReasonEl) mktReasonEl.textContent = json.market.reason;
            }

            if (totalCountEl) totalCountEl.textContent = `${state.alerts.length} 檔股票`;
            if (intervalEl) intervalEl.textContent = `每 ${json.interval_minutes} 分鐘巡檢`;

            renderAlertsTable(state.alerts);
        }
    } catch (e) {
        console.error("Failed to load alerts:", e);
        if (container) container.innerHTML = '<div class="data-row text-red">無法取得警報設定</div>';
    }
}

function renderAlertsTable(alerts) {
    const container = document.getElementById('alerts-table-container');
    if (!container) return;

    if (!alerts || alerts.length === 0) {
        container.innerHTML = `
            <div style="padding: 30px; text-align: center; color: var(--text-dim);">
                目前尚未建立任何股票警報，點擊上方「＋ 新增監控標的」開始建立！
            </div>
        `;
        return;
    }

    container.innerHTML = '';
    alerts.forEach(item => {
        const row = document.createElement('div');
        row.className = 'data-row alert-row';

        const curPrice = item.last_price || 0;
        const target = item.target_price || 0;
        const cond = item.condition || '>';

        let gapText = '尚未抓取現價';
        let progressPct = 0;
        if (curPrice > 0 && target > 0) {
            const diff = curPrice - target;
            const diffPct = ((diff / target) * 100).toFixed(2);

            if (cond === '>') {
                if (curPrice >= target) {
                    gapText = `已達標！超越目標 +$${diff.toFixed(2)}`;
                    progressPct = 100;
                } else {
                    gapText = `距離目標尚差 $${Math.abs(diff).toFixed(2)} (${diffPct}%)`;
                    progressPct = Math.min(100, Math.max(0, (curPrice / target) * 100));
                }
            } else {
                if (curPrice <= target) {
                    gapText = `已跌破目標！差額 -$${Math.abs(diff).toFixed(2)}`;
                    progressPct = 100;
                } else {
                    gapText = `距離低檔門檻差 $${diff.toFixed(2)} (+${diffPct}%)`;
                    progressPct = Math.min(100, Math.max(0, (target / curPrice) * 100));
                }
            }
        }

        row.innerHTML = `
            <div class="alert-stock-title">
                <div>${item.name || item.symbol}</div>
                <div style="font-family: var(--font-mono); font-size: 0.75rem; color: var(--text-dim);">${item.symbol}</div>
            </div>
            <div>
                <span class="alert-condition-tag" onclick="openEditAlertModal('${item.id}')" title="點擊直接修改目標價" style="cursor:pointer;">${cond} $${target.toFixed(2)} ✏️</span>
            </div>
            <div>
                <div class="alert-price-current">${curPrice > 0 ? `$${curPrice.toFixed(2)}` : '<span style="color:var(--text-dim);margin-right:4px;">--</span><button class="btn-inline-fetch" onclick="triggerImmediateAlertCheck()" title="立即連線抓取現價">即時抓取</button>'}</div>
                <div style="font-size: 0.7rem; color: var(--text-dim);">${item.last_checked ? item.last_checked.split(' ')[1] : '尚未檢查'}</div>
            </div>
            <div class="alert-gap-box">
                <div class="alert-progress-bar-bg">
                    <div class="alert-progress-fill" style="width: ${progressPct}%"></div>
                </div>
                <span class="alert-gap-text">${gapText}</span>
            </div>
            <div>
                <label class="switch" title="切換啟用/暫停">
                    <input type="checkbox" ${item.enabled ? 'checked' : ''} onchange="toggleAlertStatus('${item.id}')">
                    <span class="slider"></span>
                </label>
            </div>
            <div class="alert-actions-cell">
                <button class="btn-icon-edit" onclick="openEditAlertModal('${item.id}')" title="調整到價目標">編輯</button>
                <button class="btn-icon-del" onclick="deleteAlert('${item.id}', event)" title="刪除警報">刪除</button>
            </div>
        `;

        container.appendChild(row);
    });
}

async function loadAlertLogs() {
    const container = document.getElementById('alert-logs-container');
    try {
        const res = await fetch('/api/alerts/logs');
        const json = await res.json();

        if (json.success && json.logs) {
            container.innerHTML = '';
            if (json.logs.length === 0) {
                container.innerHTML = '<div style="padding: 20px; text-align: center; color: var(--text-dim);">暫無推播紀錄</div>';
                return;
            }

            json.logs.forEach(log => {
                const row = document.createElement('div');
                row.className = 'log-row';
                row.innerHTML = `
                    <span class="log-time">${log.timestamp}</span>
                    <span class="log-sym">${log.symbol} ${log.name || ''}</span>
                    <span style="font-family: var(--font-mono);">${log.condition || '--'}</span>
                    <span style="font-family: var(--font-mono);">${log.trigger_price > 0 ? `$${log.trigger_price}` : '--'}</span>
                    <div>
                        <span class="log-status-tag ${log.type || 'INFO'}">${log.status}</span>
                    </div>
                `;
                container.appendChild(row);
            });
        }
    } catch (e) {
        console.error("Failed to load logs:", e);
    }
}

async function toggleAlertStatus(alertId) {
    try {
        const res = await fetch('/api/alerts/toggle', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: alertId })
        });
        const json = await res.json();
        if (json.success) {
            showToast(`警報狀態已更新為：${json.enabled ? '已啟用' : '已暫停'}`, 'success');
        }
    } catch (e) {
        showToast('切換狀態失敗', 'error');
    }
}

let pendingDeleteAlertId = null;

function deleteAlert(alertId, event) {
    if (event && event.shiftKey) {
        // Shift+Click fast delete shortcut
        executeDirectDeleteAlert(alertId);
        return;
    }
    openDeleteConfirmModal(alertId);
}

function openDeleteConfirmModal(alertId) {
    pendingDeleteAlertId = alertId;
    const modal = document.getElementById('delete-confirm-modal');
    if (!modal) {
        if (confirm('確定要永久刪除這筆目標價警報規則嗎？')) {
            executeDirectDeleteAlert(alertId);
        }
        return;
    }

    const alertItem = (state.alerts || []).find(a => String(a.id) === String(alertId));
    const nameEl = document.getElementById('del-confirm-stock-name');
    const descEl = document.getElementById('del-confirm-rule-desc');
    const btn = document.getElementById('del-confirm-btn');

    if (btn) {
        btn.disabled = false;
        btn.textContent = '確認永久刪除';
    }

    if (alertItem) {
        if (nameEl) nameEl.textContent = `${alertItem.name || alertItem.symbol} (${alertItem.symbol})`;
        if (descEl) {
            const curP = alertItem.last_price > 0 ? `$${alertItem.last_price.toFixed(2)}` : '尚未取得現價';
            descEl.innerHTML = `條件門檻：<strong>${alertItem.condition || '>'} $${(alertItem.target_price || 0).toFixed(2)}</strong> | 最新市價：<strong>${curP}</strong>`;
        }
    } else {
        if (nameEl) nameEl.textContent = `警報規則 (${alertId})`;
        if (descEl) descEl.textContent = '此項規則將自監控清單永久移除';
    }

    modal.classList.add('open');
}

function closeDeleteConfirmModal() {
    const modal = document.getElementById('delete-confirm-modal');
    if (modal) modal.classList.remove('open');
    pendingDeleteAlertId = null;
}

async function executeDirectDeleteAlert(alertId) {
    try {
        let res = await fetch('/api/alerts/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: alertId })
        });
        if (!res.ok) {
            res = await fetch(`/api/alerts?id=${encodeURIComponent(alertId)}`, { method: 'DELETE' });
        }
        const json = await res.json();
        if (json.success) {
            showToast('✅ 警報規則已成功刪除！', 'success');
            state.alerts = (state.alerts || []).filter(a => String(a.id) !== String(alertId));
            renderAlertsTable(state.alerts);
            loadAlerts();
        } else {
            showToast(json.message || '刪除失敗', 'error');
        }
    } catch (e) {
        showToast('刪除請求失敗', 'error');
    }
}

async function executeDeleteAlert() {
    if (!pendingDeleteAlertId) {
        closeDeleteConfirmModal();
        return;
    }

    const alertId = pendingDeleteAlertId;
    const btn = document.getElementById('del-confirm-btn');
    if (btn) {
        btn.disabled = true;
        btn.textContent = '⏳ 正在刪除...';
    }

    try {
        let res = await fetch('/api/alerts/delete', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: alertId })
        });

        if (!res.ok) {
            res = await fetch(`/api/alerts?id=${encodeURIComponent(alertId)}`, { method: 'DELETE' });
        }

        const json = await res.json();
        if (json.success) {
            showToast('✅ 警報規則已成功刪除！', 'success');
            closeDeleteConfirmModal();
            state.alerts = (state.alerts || []).filter(a => String(a.id) !== String(alertId));
            renderAlertsTable(state.alerts);
            loadAlerts();
        } else {
            showToast(json.message || '刪除失敗', 'error');
            if (btn) {
                btn.disabled = false;
                btn.textContent = '確認永久刪除';
            }
        }
    } catch (e) {
        console.error("Delete alert error:", e);
        try {
            const resFallback = await fetch(`/api/alerts?id=${encodeURIComponent(alertId)}`, { method: 'DELETE' });
            const jsonFallback = await resFallback.json();
            if (jsonFallback.success) {
                showToast('✅ 警報規則已成功刪除！', 'success');
                closeDeleteConfirmModal();
                loadAlerts();
                return;
            }
        } catch (e2) { }
        showToast('無法完成刪除：伺服器連線錯誤', 'error');
        if (btn) {
            btn.disabled = false;
            btn.textContent = '確認永久刪除';
        }
    }
}

// Global exports for alert actions
window.deleteAlert = deleteAlert;
window.openDeleteConfirmModal = openDeleteConfirmModal;
window.closeDeleteConfirmModal = closeDeleteConfirmModal;
window.executeDeleteAlert = executeDeleteAlert;
window.executeDirectDeleteAlert = executeDirectDeleteAlert;

async function sendTestEmail() {
    showToast('正在發送 Gmail SMTP 測試信件...', 'info');
    try {
        const res = await fetch('/api/alerts/test-email', { method: 'POST' });
        const json = await res.json();
        if (json.success) {
            showToast(json.message, 'success');
            loadAlertLogs();
        } else {
            showToast(json.message || '測試信發送失敗', 'error');
        }
    } catch (e) {
        showToast('無法連線至後端伺服器發信', 'error');
    }
}

async function triggerImmediateAlertCheck() {
    const btn = document.getElementById('btn-check-now');
    const origHtml = btn ? btn.innerHTML : '';
    if (btn) {
        btn.innerHTML = '<span class="btn-icon">⏳</span> 巡檢抓取中...';
        btn.disabled = true;
    }
    showToast('正在與臺灣證券交易所/櫃買中心連線即時抓取最新成交價...', 'info');

    try {
        const res = await fetch('/api/alerts/check-now', { method: 'POST' });
        const json = await res.json();
        if (json.success) {
            showToast(json.message || '即時巡檢完成！已取得最新股價', 'success');
            if (json.alerts) {
                state.alerts = json.alerts;
                renderAlertsTable(state.alerts);
            } else {
                await loadAlerts();
            }
            loadAlertLogs();
        } else {
            showToast('巡檢失敗', 'error');
        }
    } catch (e) {
        showToast('無法連線至後端伺服器進行即時巡檢', 'error');
    } finally {
        if (btn) {
            btn.innerHTML = origHtml;
            btn.disabled = false;
        }
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// MODAL DIALOG CONTROLLER (ADD / EDIT ALERTS)
// ─────────────────────────────────────────────────────────────────────────────
function openNewAlertModal(prefill = {}) {
    const modal = document.getElementById('alert-modal');
    document.getElementById('modal-title').textContent = '◈ 新增目標價監控警報';
    document.getElementById('form-alert-id').value = '';

    const symInput = document.getElementById('form-symbol');
    symInput.value = prefill.symbol || '';
    symInput.readOnly = false;

    document.getElementById('form-name').value = prefill.name || '';
    document.getElementById('form-base-price').value = prefill.price || '0';
    document.getElementById('form-target-price').value = prefill.price ? (prefill.price * 1.05).toFixed(2) : '';
    document.getElementById('form-condition').value = '>';
    document.getElementById('form-note').value = '';

    modal.classList.add('open');
}

function openEditAlertModal(alertId) {
    const item = state.alerts.find(a => a.id === alertId);
    if (!item) return;

    const modal = document.getElementById('alert-modal');
    document.getElementById('modal-title').textContent = `◈ 調整到價目標：${item.name || item.symbol} (${item.symbol})`;
    document.getElementById('form-alert-id').value = item.id;

    const symInput = document.getElementById('form-symbol');
    symInput.value = item.symbol;
    symInput.readOnly = true;

    document.getElementById('form-name').value = item.name || '';
    document.getElementById('form-base-price').value = item.last_price || item.target_price || '0';
    document.getElementById('form-condition').value = item.condition || '>';
    document.getElementById('form-target-price').value = item.target_price ? item.target_price.toFixed(2) : '';
    document.getElementById('form-note').value = item.note || '';

    modal.classList.add('open');
}

function closeAlertModal() {
    const modal = document.getElementById('alert-modal');
    modal.classList.remove('open');
}

function applyTargetPreset(ratio) {
    let base = parseFloat(document.getElementById('form-base-price').value);
    if (!base || isNaN(base) || base <= 0) {
        base = parseFloat(document.getElementById('form-target-price').value);
    }
    if (!base || isNaN(base) || base <= 0) {
        showToast('請先輸入或抓取股票現價以進行試算', 'info');
        return;
    }

    const newTarget = (base * (1 + ratio)).toFixed(2);
    document.getElementById('form-target-price').value = newTarget;
    if (ratio > 0) {
        document.getElementById('form-condition').value = '>';
    } else {
        document.getElementById('form-condition').value = '<';
    }
    showToast(`已按基準價 $${base} 套用 ${ratio > 0 ? '+' : ''}${(ratio * 100).toFixed(0)}% = $${newTarget}`, 'info');
}

async function handleSymbolBlur(val) {
    const sym = val.trim();
    const nameInput = document.getElementById('form-name');
    if (sym && !nameInput.value) {
        try {
            const res = await fetch(`/api/quote?symbol=${encodeURIComponent(sym)}`);
            const json = await res.json();
            if (json.success && json.data) {
                nameInput.value = json.data.name;
                const baseInput = document.getElementById('form-base-price');
                if (baseInput) baseInput.value = json.data.price;
                const priceInput = document.getElementById('form-target-price');
                if (!priceInput.value && json.data.price) {
                    priceInput.value = (json.data.price * 1.05).toFixed(2);
                }
            }
        } catch (e) { }
    }
}

async function handleAlertFormSubmit(e) {
    e.preventDefault();

    const id = document.getElementById('form-alert-id').value;
    const symbol = document.getElementById('form-symbol').value.trim();
    const name = document.getElementById('form-name').value.trim();
    const condition = document.getElementById('form-condition').value;
    const targetPrice = parseFloat(document.getElementById('form-target-price').value);
    const note = document.getElementById('form-note').value.trim();

    if (!symbol || isNaN(targetPrice) || targetPrice <= 0) {
        showToast('請正確填寫股票代碼與目標價格', 'error');
        return;
    }

    try {
        const res = await fetch('/api/alerts', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                id: id || undefined,
                symbol,
                name: name || symbol,
                condition,
                target_price: targetPrice,
                note
            })
        });

        const json = await res.json();
        if (json.success) {
            showToast(json.message || '警報規則已儲存並即時取得最新現價！', 'success');
            closeAlertModal();
            if (json.alerts) {
                state.alerts = json.alerts;
                renderAlertsTable(state.alerts);
            } else {
                loadAlerts();
            }
        } else {
            showToast(json.message || '儲存失敗', 'error');
        }
    } catch (err) {
        showToast('伺服器錯誤，無法儲存警報', 'error');
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// GLOBAL SETTINGS MODAL CONTROLLER
// ─────────────────────────────────────────────────────────────────────────────
async function openSettingsModal() {
    const modal = document.getElementById('settings-modal');
    try {
        const res = await fetch('/api/alerts/settings');
        const json = await res.json();
        if (json.success && json.settings) {
            const s = json.settings;
            document.getElementById('cfg-email').value = s.receiver_email || '';
            document.getElementById('cfg-interval').value = String(s.check_interval_minutes || 5);
            document.getElementById('cfg-cooldown').value = String(s.cooldown_hours || 3);
            document.getElementById('cfg-auto-pause').value = s.auto_pause_on_trigger ? "true" : "false";
            document.getElementById('cfg-skip-market').value = s.skip_market_check ? "true" : "false";
        }
    } catch (e) {
        console.error("Failed to load alert settings:", e);
    }
    modal.classList.add('open');
}

function closeSettingsModal() {
    const modal = document.getElementById('settings-modal');
    modal.classList.remove('open');
}

async function handleSettingsFormSubmit(e) {
    e.preventDefault();
    const receiver_email = document.getElementById('cfg-email').value.trim();
    const check_interval_minutes = parseInt(document.getElementById('cfg-interval').value, 10);
    const cooldown_hours = parseFloat(document.getElementById('cfg-cooldown').value);
    const auto_pause_on_trigger = document.getElementById('cfg-auto-pause').value === 'true';
    const skip_market_check = document.getElementById('cfg-skip-market').value === 'true';

    try {
        const res = await fetch('/api/alerts/settings', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                receiver_email,
                check_interval_minutes,
                cooldown_hours,
                auto_pause_on_trigger,
                skip_market_check
            })
        });
        const json = await res.json();
        if (json.success) {
            showToast('已成功更新到價通知全域設定！', 'success');
            closeSettingsModal();
            loadAlerts();
        } else {
            showToast(json.message || '更新失敗', 'error');
        }
    } catch (err) {
        showToast('無法儲存設定：網路或伺服器連線錯誤', 'error');
    }
}

// ─────────────────────────────────────────────────────────────────────────────
// INITIALIZATION
// ─────────────────────────────────────────────────────────────────────────────
window.addEventListener('DOMContentLoaded', () => {
    initClock();
    initTabs();
    initAutocomplete();

    // Start Taiwan Indices ticker loop (every 15s)
    fetchTwIndices();
    setInterval(fetchTwIndices, 15000);

    // Initial tab
    switchTab('trending');

    // Pre-fetch alerts to setup header badge
    fetch('/api/alerts')
        .then(r => r.json())
        .then(json => {
            if (json.success) {
                if (json.market) updateMarketHeaderBadge(json.market);
                const navBadge = document.getElementById('nav-alert-badge');
                if (navBadge && json.alerts) navBadge.textContent = json.alerts.length;
            }
        })
        .catch(() => { });

    // Update favorite count badge
    const favBadge = document.getElementById('nav-fav-badge');
    if (favBadge) favBadge.textContent = state.favorites.length;

    // Auto-refresh alerts tab every 15 seconds if currently viewing
    setInterval(() => {
        if (state.currentTab === 'alerts') {
            loadAlerts();
            loadAlertLogs();
        }
    }, 15000);
});

// ─────────────────────────────────────────────────────────────────────────────
// INSTITUTIONAL DCF 5x5 SENSITIVITY, COMPS PEER ANALYSIS & MARKDOWN REPORT EXPORT
// ─────────────────────────────────────────────────────────────────────────────
function renderDCFValuation(dcfData, currentPrice) {
    const dcf = dcfData || {};
    const fairValEl = document.getElementById('dcf-fair-val');
    const safetyEl = document.getElementById('dcf-safety-margin');
    const statusEl = document.getElementById('dcf-status-tag');
    const badgeEl = document.getElementById('dcf-assumptions-badge');
    const rangeRow = document.getElementById('dcf-range-row');
    const sensWrap = document.getElementById('dcf-sensitivity-wrap');
    const sensTable = document.getElementById('dcf-sens-table');
    const noteEl = document.getElementById('dcf-assumptions-note');

    if (!fairValEl || !safetyEl || !statusEl) return;

    if (dcf.available) {
        fairValEl.textContent = `$${formatNumber(dcf.fair_value, 2)}`;
        const isSafe = dcf.margin_of_safety_pct > 0;
        safetyEl.textContent = `${isSafe ? '+' : ''}${dcf.margin_of_safety_pct}%`;
        safetyEl.className = `dcf-value ${isSafe ? 'text-green' : 'text-red'}`;

        statusEl.textContent = dcf.status;
        if (dcf.status.includes('低估')) {
            statusEl.className = 'dcf-status-badge text-green';
            statusEl.style.background = 'var(--color-up-bg)';
        } else if (dcf.status.includes('高估')) {
            statusEl.className = 'dcf-status-badge text-red';
            statusEl.style.background = 'var(--color-down-bg)';
        } else {
            statusEl.className = 'dcf-status-badge';
            statusEl.style.background = 'var(--bg-inset)';
            statusEl.style.color = 'var(--accent-amber)';
        }

        const a = dcf.assumptions || {};
        if (badgeEl && a.wacc_pct) {
            badgeEl.textContent = `5Y 成長 ${a.growth_rate_pct}% · WACC ${a.wacc_pct}% · g ${a.terminal_g_pct}%`;
        }
        if (noteEl && a.fcf_formatted) {
            noteEl.textContent = `※ 基準假設：FCF ${a.fcf_formatted}、5年成長率 ${a.growth_rate_pct}%、WACC ${a.wacc_pct}%、永續成長率 ${a.terminal_g_pct}%、${a.net_debt_formatted}。`;
        }

        // Bear / Base / Bull range
        if (rangeRow && dcf.range) {
            rangeRow.style.display = 'grid';
            const bearEl = document.getElementById('dcf-bear-val');
            const baseEl = document.getElementById('dcf-base-val');
            const bullEl = document.getElementById('dcf-bull-val');
            if (bearEl) bearEl.textContent = dcf.range.bear ? `$${formatNumber(dcf.range.bear, 2)}` : '--';
            if (baseEl) baseEl.textContent = dcf.range.base ? `$${formatNumber(dcf.range.base, 2)}` : '--';
            if (bullEl) bullEl.textContent = dcf.range.bull ? `$${formatNumber(dcf.range.bull, 2)}` : '--';
        }

        // 5x5 Sensitivity Table
        const sens = dcf.sensitivity;
        if (sensWrap && sensTable && sens && sens.matrix && sens.matrix.length === 5) {
            sensWrap.style.display = 'block';
            const priceRef = Number(currentPrice) || Number(dcf.current_price) || 0;
            let html = '<thead><tr><th class="sens-corner">WACC \\ g</th>';
            sens.term_labels.forEach(gl => {
                html += `<th>${gl}</th>`;
            });
            html += '</tr></thead><tbody>';

            sens.matrix.forEach((row, rIdx) => {
                html += `<tr><th>${sens.wacc_labels[rIdx]}</th>`;
                row.forEach((val, cIdx) => {
                    const isCenter = rIdx === 2 && cIdx === 2;
                    let cls = '';
                    if (isCenter) {
                        cls = 'sens-base-cell';
                    } else if (val != null && priceRef > 0) {
                        cls = val >= priceRef ? 'sens-upside' : 'sens-downside';
                    }
                    const txt = val != null ? formatNumber(val, 1) : '--';
                    html += `<td class="${cls}">${txt}</td>`;
                });
                html += '</tr>';
            });
            html += '</tbody>';
            sensTable.innerHTML = html;
        }
    } else {
        fairValEl.textContent = '不適用';
        safetyEl.textContent = '--';
        safetyEl.className = 'dcf-value';
        statusEl.textContent = dcf.note || '數據未齊全';
        statusEl.className = 'dcf-status-badge';
        statusEl.style.background = 'var(--bg-inset)';
        statusEl.style.color = 'var(--text-muted)';
        if (badgeEl) badgeEl.textContent = '現金流數據不足';
        if (rangeRow) rangeRow.style.display = 'none';
        if (sensWrap) sensWrap.style.display = 'none';
        if (noteEl) noteEl.textContent = `※ ${dcf.note || '自由現金流數據不足或為負值，不適用 DCF 折現模型。'}`;
    }
}

async function loadCompsAnalysis(symbol) {
    const tbody = document.getElementById('comps-table-tbody');
    const badge = document.getElementById('comps-group-badge');
    if (!tbody) return;

    state.currentCompsData = null;
    if (badge) badge.textContent = '抓取同業財務倍數中...';
    tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted">正在平行抓取同業財務與估值倍數...</td></tr>';

    try {
        const res = await fetch(`/api/valuation/comps?symbol=${encodeURIComponent(symbol)}`);
        const data = await res.json();
        if (data.success) {
            state.currentCompsData = data;
            renderCompsAnalysis(data);
        } else {
            if (badge) badge.textContent = '無同業資料';
            tbody.innerHTML = `<tr><td colspan="9" class="text-center text-muted">${data.message || '暫無同業估值倍數資料'}</td></tr>`;
        }
    } catch (e) {
        console.error('Error loading comps:', e);
        if (badge) badge.textContent = '連線逾時';
        tbody.innerHTML = '<tr><td colspan="9" class="text-center text-muted">同業估值資料載入失敗</td></tr>';
    }
}

function renderCompsAnalysis(data) {
    const tbody = document.getElementById('comps-table-tbody');
    const badge = document.getElementById('comps-group-badge');
    const peEl = document.getElementById('comps-implied-pe');
    const peSubEl = document.getElementById('comps-implied-pe-sub');
    const pbEl = document.getElementById('comps-implied-pb');
    const posEl = document.getElementById('comps-positioning');
    const cntEl = document.getElementById('comps-peer-count');

    if (!tbody) return;

    const peerCount = (data.rows || []).filter(r => !r.is_target).length;
    if (badge) badge.textContent = `${data.group_name || '同業群組'} (${peerCount} 檔同業)`;
    if (cntEl) cntEl.textContent = `排除標的本身，採 ${peerCount} 檔同業中位數`;

    const imp = data.implied || {};
    if (peEl) {
        peEl.textContent = imp.pe_price != null ? `$${formatNumber(imp.pe_price, 2)}` : '不適用';
    }
    if (peSubEl) {
        if (imp.pe_upside_pct != null) {
            const isUp = imp.pe_upside_pct >= 0;
            peSubEl.textContent = `隱含空間 ${isUp ? '+' : ''}${imp.pe_upside_pct}%`;
            peSubEl.className = `comps-implied-sub ${isUp ? 'text-green' : 'text-red'}`;
        } else {
            peSubEl.textContent = 'EPS 為負或缺失';
            peSubEl.className = 'comps-implied-sub';
        }
    }
    if (pbEl) {
        pbEl.textContent = imp.pb_price != null ? `$${formatNumber(imp.pb_price, 2)}` : '不適用';
    }
    if (posEl) {
        posEl.textContent = imp.positioning || '--';
        if ((imp.positioning || '').includes('折價')) {
            posEl.className = 'comps-implied-val text-green';
        } else if ((imp.positioning || '').includes('溢價')) {
            posEl.className = 'comps-implied-val text-red';
        } else {
            posEl.className = 'comps-implied-val';
        }
    }

    const fmtMult = (v, suffix = 'x') => (v != null ? `${formatNumber(v, 1)}${suffix}` : '--');
    const fmtPct = (v) => (v != null ? `${formatNumber(v, 1)}%` : '--');

    let html = '';
    (data.rows || []).forEach(r => {
        const rowCls = r.is_target ? 'comps-target-row' : '';
        const targetBadge = r.is_target ? '<span class="comps-target-pill">標的</span>' : '';
        html += `
            <tr class="${rowCls}">
                <td>
                    <button class="comps-peer-link" onclick="loadQuickQuote('${r.symbol}')">
                        <span>${r.symbol} ${r.name}</span>${targetBadge}
                    </button>
                </td>
                <td class="num-cell">$${formatNumber(r.price, 2)}</td>
                <td class="num-cell">${r.market_cap || '--'}</td>
                <td class="num-cell">${fmtMult(r.pe)}</td>
                <td class="num-cell">${fmtMult(r.pb)}</td>
                <td class="num-cell">${fmtMult(r.ev_ebitda)}</td>
                <td class="num-cell">${fmtPct(r.roe_pct)}</td>
                <td class="num-cell">${fmtPct(r.gross_margin_pct)}</td>
                <td class="num-cell">${fmtPct(r.dividend_yield_pct)}</td>
            </tr>
        `;
    });

    const med = data.peer_median || {};
    const avg = data.peer_mean || {};
    html += `
        <tr class="comps-stat-row">
            <td>同業中位數 (Peer Median)</td>
            <td class="num-cell">--</td>
            <td class="num-cell">--</td>
            <td class="num-cell">${fmtMult(med.pe)}</td>
            <td class="num-cell">${fmtMult(med.pb)}</td>
            <td class="num-cell">${fmtMult(med.ev_ebitda)}</td>
            <td class="num-cell">${fmtPct(med.roe_pct)}</td>
            <td class="num-cell">${fmtPct(med.gross_margin_pct)}</td>
            <td class="num-cell">${fmtPct(med.dividend_yield_pct)}</td>
        </tr>
        <tr class="comps-stat-row">
            <td>同業平均 (Peer Mean)</td>
            <td class="num-cell">--</td>
            <td class="num-cell">--</td>
            <td class="num-cell">${fmtMult(avg.pe)}</td>
            <td class="num-cell">${fmtMult(avg.pb)}</td>
            <td class="num-cell">${fmtMult(avg.ev_ebitda)}</td>
            <td class="num-cell">${fmtPct(avg.roe_pct)}</td>
            <td class="num-cell">${fmtPct(avg.gross_margin_pct)}</td>
            <td class="num-cell">${fmtPct(avg.dividend_yield_pct)}</td>
        </tr>
    `;

    tbody.innerHTML = html;
}

function exportResearchMarkdown() {
    const q = state.currentQuoteData;
    if (!q) {
        showToast('請先查詢一檔個股再匯出研報', 'error');
        return;
    }

    const today = new Date().toISOString().slice(0, 10);
    const dec = q.decision || {};
    const dcf = q.dcf || {};
    const fund = q.fundamentals || {};
    const comps = state.currentCompsData;

    const lines = [];
    lines.push(`# ${q.name} (${q.symbol}) — 機構級個股研報摘要`);
    lines.push(`> 產出日期：${today} ｜ 來源：Finango Equity & Quant Desk ｜ 市場：${q.market_type || q.market}`);
    lines.push('');
    lines.push('## 1. 即時行情與基本面快照');
    lines.push('| 指標 | 數值 | 指標 | 數值 |');
    lines.push('| :--- | ---: | :--- | ---: |');
    lines.push(`| 最新成交價 | $${formatNumber(q.price, 2)} | 漲跌幅 | ${(q.change >= 0 ? '+' : '')}${formatNumber(q.change, 2)} (${(q.change_pct >= 0 ? '+' : '')}${formatNumber(q.change_pct, 2)}%) |`);
    lines.push(`| 總市值 | ${q.market_cap || 'N/A'} | 52 週區間 | ${q.low_52w} ~ ${q.high_52w} |`);
    lines.push(`| 本益比 (P/E) | ${q.pe || 'N/A'} | 股價淨值比 (P/B) | ${fund.pb != null ? fund.pb + 'x' : 'N/A'} |`);
    lines.push(`| EV/EBITDA | ${fund.ev_ebitda != null ? fund.ev_ebitda + 'x' : 'N/A'} | ROE | ${fund.roe_pct != null ? fund.roe_pct + '%' : 'N/A'} |`);
    lines.push(`| 毛利率 | ${fund.gross_margin_pct != null ? fund.gross_margin_pct + '%' : 'N/A'} | 現金殖利率 | ${fund.dividend_yield_pct != null ? fund.dividend_yield_pct + '%' : 'N/A'} |`);
    lines.push('');

    if (dec.available) {
        lines.push('## 2. 多因子量化決策與操作點位');
        lines.push(`- **綜合評級**：${dec.rating}（量化評分：**${dec.score} / 100**）`);
        lines.push(`- **操作建議**：${dec.action_plan || '--'}`);
        lines.push(`- **建議進場價**：$${formatNumber(dec.entry_price, 2)} ｜ **目標停利價**：$${formatNumber(dec.target_price, 2)} ｜ **紀律停損價**：$${formatNumber(dec.stop_loss, 2)} ｜ **風險報酬比**：${dec.risk_reward_ratio || '--'}`);
        if (dec.reasons && dec.reasons.length) {
            lines.push('- **核心依據**：');
            dec.reasons.forEach(r => lines.push(`  - ${r}`));
        }
        lines.push('');
    }

    lines.push('## 3. DCF 現金流折現與敏感度估值');
    if (dcf.available) {
        const a = dcf.assumptions || {};
        lines.push(`- **基準公允價 (Base)**：$${formatNumber(dcf.fair_value, 2)}（安全邊際：${dcf.margin_of_safety_pct > 0 ? '+' : ''}${dcf.margin_of_safety_pct}%，結論：**${dcf.status}**）`);
        if (dcf.range) {
            lines.push(`- **估值區間**：Bear $${formatNumber(dcf.range.bear, 2)} ～ Base $${formatNumber(dcf.range.base, 2)} ～ Bull $${formatNumber(dcf.range.bull, 2)}`);
        }
        if (a.wacc_pct) {
            lines.push(`- **核心假設**：FCF ${a.fcf_formatted}、5Y 成長率 ${a.growth_rate_pct}%、WACC ${a.wacc_pct}%、永續成長率 ${a.terminal_g_pct}%、${a.net_debt_formatted}`);
        }
        if (dcf.sensitivity && dcf.sensitivity.matrix) {
            lines.push('');
            lines.push('| WACC \\\\ g | ' + dcf.sensitivity.term_labels.join(' | ') + ' |');
            lines.push('| :--- | ' + dcf.sensitivity.term_labels.map(() => '---:').join(' | ') + ' |');
            dcf.sensitivity.matrix.forEach((row, rIdx) => {
                const cells = row.map((v, cIdx) => {
                    const txt = v != null ? `$${formatNumber(v, 1)}` : '--';
                    return (rIdx === 2 && cIdx === 2) ? `**${txt}**` : txt;
                });
                lines.push(`| ${dcf.sensitivity.wacc_labels[rIdx]} | ${cells.join(' | ')} |`);
            });
        }
    } else {
        lines.push(`- ${dcf.note || '自由現金流數據不足，不適用 DCF 折現模型。'}`);
    }
    lines.push('');

    if (comps && comps.success) {
        const imp = comps.implied || {};
        lines.push(`## 4. 同業估值比較表 (${comps.group_name})`);
        lines.push(`- **相對定位**：${imp.positioning || '--'} ｜ **同業中位數 P/E 隱含價**：${imp.pe_price != null ? '$' + formatNumber(imp.pe_price, 2) : 'N/A'} ｜ **同業中位數 P/B 隱含價**：${imp.pb_price != null ? '$' + formatNumber(imp.pb_price, 2) : 'N/A'}`);
        lines.push('');
        lines.push('| 標的 | 現價 | 總市值 | P/E | P/B | EV/EBITDA | ROE | 毛利率 | 殖利率 |');
        lines.push('| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');
        const fm = (v, s = 'x') => (v != null ? `${formatNumber(v, 1)}${s}` : '--');
        const fp = (v) => (v != null ? `${formatNumber(v, 1)}%` : '--');
        (comps.rows || []).forEach(r => {
            const label = r.is_target ? `**${r.symbol} ${r.name}**` : `${r.symbol} ${r.name}`;
            lines.push(`| ${label} | $${formatNumber(r.price, 2)} | ${r.market_cap} | ${fm(r.pe)} | ${fm(r.pb)} | ${fm(r.ev_ebitda)} | ${fp(r.roe_pct)} | ${fp(r.gross_margin_pct)} | ${fp(r.dividend_yield_pct)} |`);
        });
        const med = comps.peer_median || {};
        lines.push(`| **同業中位數** | -- | -- | **${fm(med.pe)}** | **${fm(med.pb)}** | **${fm(med.ev_ebitda)}** | **${fp(med.roe_pct)}** | **${fp(med.gross_margin_pct)}** | **${fp(med.dividend_yield_pct)}** |`);
        lines.push('');
    }

    lines.push('---');
    lines.push('*免責聲明：本報告由 Finango 自動化數據模型產出，僅供投資研究與模型參考，不構成任何買賣建議。*');

    const mdContent = lines.join('\n');
    const blob = new Blob([mdContent], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `Finango_研報_${q.symbol}_${today}.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(mdContent).catch(() => { });
    }
    showToast(`已匯出「${q.symbol} ${q.name}」機構研報 (.md) 並複製到剪貼簿`, 'success');
}
