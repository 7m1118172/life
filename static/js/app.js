// State Management
const state = {
    businessId: document.getElementById('business-id')?.value,
    businessSlug: document.getElementById('business-slug')?.value,
    currentPanel: 'staff',
    theme: localStorage.getItem('pos_theme') || 'light',
    lang: 'ar',
    currency: localStorage.getItem('pos_currency') || 'SAR',
    categories: [],
    items: [],
    cart: [],
    searchQuery: '',
    currentCategory: 'all',
    rates: { 'SAR': 1, 'USD': 0.27, 'BHD': 0.1, 'AED': 0.98 },
    coupons: []
};

const translations = {
    ar: {
        staff: 'الموظف', admin: 'المدير', add_cat: 'إضافة صنف',
        add_item: 'إضافة طبق/منتج', inventory: 'قائمة الأصناف',
        search: 'بحث عن صنف...', all: 'الكل', total: 'الإجمالي',
        subtotal: 'المجموع', pay: 'تأكيد الدفع', clear: 'مسح', calc: 'آلة حاسبة'
    },
    en: {
        staff: 'Staff', admin: 'Admin', add_cat: 'Add Category',
        add_item: 'Add Item', inventory: 'Inventory List',
        search: 'Search product...', all: 'All', total: 'Total',
        subtotal: 'Subtotal', pay: 'Checkout', clear: 'Clear', calc: 'Calculator'
    }
};

const elements = {
    navStaff: document.getElementById('nav-staff'),
    navAdmin: document.getElementById('nav-admin'),
    staffPanel: document.getElementById('staff-panel'),
    adminPanel: document.getElementById('admin-panel'),
    themeToggle: document.getElementById('theme-toggle'),
    themeIcon: document.getElementById('theme-icon'),
    currencySelect: document.getElementById('currency-select'),
    posCategories: document.getElementById('pos-categories'),
    posProducts: document.getElementById('pos-products'),
    productSearch: document.getElementById('product-search'),
    cartItems: document.getElementById('cart-items'),
    grandTotal: document.getElementById('grand-total'),
    subtotal: document.getElementById('subtotal'),
    addCategoryForm: document.getElementById('add-category-form'),
    addItemForm: document.getElementById('add-item-form'),
    itemCategorySelect: document.getElementById('item-category'),
    inventoryTbody: document.getElementById('inventory-tbody'),
    securityOverlay: document.getElementById('security-overlay'),
    securityTitle: document.getElementById('security-title'),
    securityDesc: document.getElementById('security-desc'),
    adminPassInput: document.getElementById('admin-pass-input'),
    adminPassConfirm: document.getElementById('admin-pass-confirm'),
    securityConfirmGroup: document.getElementById('security-confirm-group'),
    securityConfirmBtn: document.getElementById('security-confirm-btn'),
    securityCancelBtn: document.getElementById('security-cancel-btn'),
    loyaltyListTbody: document.getElementById('loyalty-list-tbody')
};

// Initialize
async function init() {
    // Basic Auth Check
    if (!sessionStorage.getItem('is_auth_' + state.businessSlug)) {
        window.location.href = `/${state.businessSlug}/login`;
        return;
    }

    applyTheme(state.theme);
    await fetchData();
    renderAll();
    setupEventListeners();
    initCalculator();
    setupLoyaltyListeners();
}

async function fetchData() {
    if (!state.businessId) return;
    try {
        const [catRes, itemRes, loyaltyRes] = await Promise.all([
            fetch(`/api/${state.businessId}/categories`),
            fetch(`/api/${state.businessId}/items`),
            fetch(`/api/${state.businessId}/loyalty-list`).catch(() => null)
        ]);
        
        if (!catRes.ok || !itemRes.ok) throw new Error("Server Error");
        
        state.categories = await catRes.json();
        state.items = await itemRes.json();
        
        if (loyaltyRes && loyaltyRes.ok) {
            const loyaltyData = await loyaltyRes.json();
            renderLoyaltyList(loyaltyData);
        }

        // Fill category select
        if (elements.itemCategorySelect) {
            const options = state.categories.map(c => `<option value="${c.id}">${state.lang === 'ar' ? c.name_ar : c.name_en}</option>`).join('');
            elements.itemCategorySelect.innerHTML = `<option value="">اختر الصنف</option>` + options;
        }
        
    } catch (e) {
        console.error("Fetch Data Error:", e);
    }
}

function handleAuthError() {
    if (typeof state !== 'undefined' && state.businessSlug) {
        showToast("⚠️ انتهت جلسة العمل أو غير مصرح لك. يرجى إعادة تسجيل الدخول.", "error");
        sessionStorage.removeItem('is_auth_' + state.businessSlug);
        setTimeout(() => window.location.href = `/${state.businessSlug}/login`, 2000);
    } else {
        console.error("Auth Error in non-business context");
    }
}

function showToast(msg, type = 'success') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `<span>${msg}</span>`;
    container.appendChild(toast);
    setTimeout(() => toast.remove(), 4000);
}

function showLoader(msg = "جاري العمل بذكاء...") {
    const loader = document.getElementById('loader-overlay');
    const loaderMsg = document.getElementById('loader-msg');
    if (loader && loaderMsg) {
        loaderMsg.innerText = msg;
        loader.style.display = 'flex';
    }
}

function hideLoader() {
    const loader = document.getElementById('loader-overlay');
    if (loader) loader.style.display = 'none';
}

function setupEventListeners() {
    // Theme
    elements.themeToggle.onclick = () => {
        state.theme = state.theme === 'light' ? 'dark' : 'light';
        localStorage.setItem('pos_theme', state.theme);
        applyTheme(state.theme);
    };

    // Currency
    elements.currencySelect.onchange = (e) => {
        state.currency = e.target.value;
        localStorage.setItem('pos_currency', state.currency);
        renderAll();
    };

    // Nav
    elements.navStaff.onclick = () => switchPanel('staff');
    elements.navAdmin.onclick = () => openSecurityModal('admin');

    // Forms
    elements.addCategoryForm?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const data = {
            name_ar: document.getElementById('cat-name-ar').value,
            name_en: document.getElementById('cat-name-en').value
        };
        try {
            const res = await fetch(`/api/${state.businessId}/categories`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(data)
            });
            
            if (res.status === 403) return handleAuthError();

            if (res.ok) {
                elements.addCategoryForm.reset();
                await fetchData();
                renderAll();
            } else {
                showToast(`⚠️ فشل حفظ الصنف - رمز الخطأ: ${res.status}`, "error");
            }
        } catch (err) { showToast("❌ حدث خطأ في النظام", "error"); }
    });

    elements.addItemForm?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const itemId = document.getElementById('edit-item-id').value;
        const formData = new FormData();
        formData.append('name_ar', document.getElementById('item-name-ar').value);
        formData.append('name_en', document.getElementById('item-name-en').value);
        formData.append('price', parseFloat(document.getElementById('item-price').value) / state.rates[state.currency]);
        formData.append('category_id', elements.itemCategorySelect.value);
        
        const fileInput = document.getElementById('item-image-file');
        if (fileInput && fileInput.files[0]) formData.append('image_file', fileInput.files[0]);
        
        const urlInput = document.getElementById('item-image');
        if (urlInput && urlInput.value) formData.append('image_url', urlInput.value);

        const btn = document.getElementById('item-save-btn');
        btn.disabled = true;
        
        try {
            const targetUrl = itemId ? `/api/${state.businessId}/items/${itemId}` : `/api/${state.businessId}/items`;
            const method = itemId ? 'PUT' : 'POST';
            const res = await fetch(targetUrl, { method, body: formData });

            if (res.status === 403) return handleAuthError();

            if (res.ok) {
                showToast("✅ تم الحفظ بنجاح", "success");
                resetItemForm();
                await fetchData();
                renderAll();
            }
        } catch (err) { showToast("فشل الحفظ", "error"); }
        finally { btn.disabled = false; }
    });

    // Search
    elements.productSearch.oninput = (e) => {
        state.searchQuery = e.target.value.toLowerCase();
        renderProducts();
    };

    // Clear Cart
    document.getElementById('clear-cart').onclick = () => {
        state.cart = [];
        renderCart();
    };
    
    // Checkout
    document.querySelector('.checkout-btn').onclick = confirmCheckout;
}

function applyTheme(theme) {
    document.body.className = theme + '-mode';
    document.documentElement.className = theme + '-mode';
    elements.themeIcon.setAttribute('data-lucide', theme === 'light' ? 'moon' : 'sun');
    lucide.createIcons();
}

function switchPanel(panel) {
    state.currentPanel = panel;
    elements.staffPanel.classList.toggle('active', panel === 'staff');
    elements.adminPanel.classList.toggle('active', panel === 'admin');
    elements.navStaff.classList.toggle('active', panel === 'staff');
    elements.navAdmin.classList.toggle('active', panel === 'admin');

    if (panel === 'admin') {
        updateAnalytics();
        renderInventory();
    }
}

function openSecurityModal(panelType) {
    elements.securityOverlay.style.display = 'flex';
    elements.adminPassInput.value = '';
    elements.adminPassConfirm.value = '';
    
    fetch(`/api/${state.businessId}/admin-auth`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password: '', mode: 'check' })
    }).then(res => {
        if (res.status === 403) return handleAuthError();
        if (res.status === 404) {
            elements.securityTitle.innerText = "تعيين كلمة سر المدير";
            elements.securityDesc.innerText = "يرجى تعيين كلمة سر لحماية لوحة التحكم";
            elements.securityConfirmGroup.style.display = 'block';
            elements.securityOverlay.dataset.mode = 'set';
        } else {
            elements.securityTitle.innerText = "دخول المدير";
            elements.securityDesc.innerText = "أدخل كلمة المرور للمتابعة";
            elements.securityConfirmGroup.style.display = 'none';
            elements.securityOverlay.dataset.mode = 'check';
        }
    });
}

elements.securityConfirmBtn.onclick = async () => {
    const p = elements.adminPassInput.value;
    const cp = elements.adminPassConfirm.value;
    const mode = elements.securityOverlay.dataset.mode;

    if (mode === 'set') {
        if (p !== cp) return showToast("كلمات المرور غير متطابقة", "error");
        const res = await fetch(`/api/${state.businessId}/admin-auth`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password: p, mode: 'set' })
        });
        if (res.status === 403) return handleAuthError();
    } else {
        const res = await fetch(`/api/${state.businessId}/admin-auth`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ password: p, mode: 'check' })
        });
        if (res.status === 403) return handleAuthError();
        if (!res.ok) return showToast("كلمة السر خاطئة", "error");
    }
    
    elements.securityOverlay.style.display = 'none';
    switchPanel('admin');
};

elements.securityCancelBtn.onclick = () => elements.securityOverlay.style.display = 'none';

function renderAll() {
    renderCategories();
    renderProducts();
    renderCart();
    renderInventory();
    updateAnalytics();
}

function renderCategories() {
    let html = `<button class="cat-btn ${state.currentCategory === 'all' ? 'active' : ''}" onclick="filterCategory('all')">${translations[state.lang].all}</button>`;
    state.categories.forEach(cat => {
        html += `<button class="cat-btn ${state.currentCategory == cat.id ? 'active' : ''}" onclick="filterCategory(${cat.id})">${state.lang === 'ar' ? cat.name_ar : cat.name_en}</button>`;
    });
    elements.posCategories.innerHTML = html;
}

window.filterCategory = (id) => {
    state.currentCategory = id;
    renderCategories();
    renderProducts();
};

function renderProducts() {
    const filtered = state.items.filter(i => {
        const matchesCat = state.currentCategory === 'all' || i.category_id == state.currentCategory;
        const name = (state.lang === 'ar' ? i.name_ar : i.name_en).toLowerCase();
        return matchesCat && name.includes(state.searchQuery);
    });

    elements.posProducts.innerHTML = filtered.map(i => `
        <div class="product-card" onclick="addToCart(${i.id})">
            <div class="product-img">${i.image_url ? `<img src="${i.image_url}" style="width:100%;height:100%;object-fit:cover;">` : '🍽️'}</div>
            <div class="product-info">
                <h4>${state.lang === 'ar' ? i.name_ar : i.name_en}</h4>
                <p class="product-price">${formatCurrency(i.price)}</p>
            </div>
        </div>
    `).join('');
}

window.addToCart = (id) => {
    const item = state.items.find(i => i.id === id);
    const inCart = state.cart.find(c => c.id === id);
    if (inCart) inCart.qty++;
    else state.cart.push({ ...item, qty: 1 });
    renderCart();
};

function renderCart() {
    elements.cartItems.innerHTML = state.cart.map((item, idx) => `
        <div class="cart-item">
            <div class="cart-item-info">
                <span>${state.lang === 'ar' ? item.name_ar : item.name_en}</span>
                <small>${formatCurrency(item.price)} x ${item.qty}</small>
            </div>
            <div class="cart-item-actions">
                <button onclick="updateQty(${idx}, -1)">-</button>
                <button onclick="updateQty(${idx}, 1)">+</button>
            </div>
        </div>
    `).join('');

    const total = state.cart.reduce((sum, item) => sum + (item.price * item.qty), 0);
    elements.subtotal.innerText = formatCurrency(total);
    elements.grandTotal.innerText = formatCurrency(total);
}

window.updateQty = (idx, delta) => {
    state.cart[idx].qty += delta;
    if (state.cart[idx].qty <= 0) state.cart.splice(idx, 1);
    renderCart();
};

function formatCurrency(val) {
    const converted = val * state.rates[state.currency];
    return `${converted.toFixed(2)} ${state.currency}`;
}

async function confirmCheckout() {
    if (state.cart.length === 0) return showToast("السلة فارغة", "error");
    const phone = prompt("أدخل رقم هاتف الزبون (اختياري لنظام الولاء):");
    
    const data = {
        items: state.cart,
        customer_phone: phone,
        total: state.cart.reduce((s, i) => s + (i.price * i.qty), 0)
    };

    const res = await fetch(`/api/${state.businessId}/orders`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });

    if (res.status === 403) return handleAuthError();

    if (res.ok) {
        showToast("✅ تم الدفع بنجاح", "success");
        state.cart = [];
        renderCart();
    }
}

function renderInventory() {
    if (!elements.inventoryTbody) return;
    elements.inventoryTbody.innerHTML = state.items.map(item => `
        <tr>
            <td>${state.lang === 'ar' ? item.name_ar : item.name_en}</td>
            <td>${item.category_name || '--'}</td>
            <td>${formatCurrency(item.price)}</td>
            <td>
                <button class="icon-btn" onclick="editItem(${item.id})"><i data-lucide="edit"></i></button>
                <button class="icon-btn" style="color:#ef4444;" onclick="deleteItem(${item.id})"><i data-lucide="trash-2"></i></button>
            </td>
        </tr>
    `).join('');
    lucide.createIcons();
}

window.editItem = (id) => {
    const item = state.items.find(i => i.id === id);
    document.getElementById('edit-item-id').value = item.id;
    document.getElementById('item-name-ar').value = item.name_ar;
    document.getElementById('item-name-en').value = item.name_en;
    document.getElementById('item-price').value = (item.price * state.rates[state.currency]).toFixed(2);
    elements.itemCategorySelect.value = item.category_id;
    document.getElementById('item-image').value = item.image_url || '';
    document.getElementById('item-form-title').innerText = "تعديل المنتج";
    document.getElementById('item-save-btn').innerText = "تحديث التغييرات";
    document.getElementById('item-cancel-edit').style.display = 'block';
};

window.deleteItem = async (id) => {
    if (confirm("حذف هذا المنتج؟")) {
        const res = await fetch(`/api/${state.businessId}/items/${id}`, { method: 'DELETE' });
        if (res.status === 403) return handleAuthError();
        await fetchData();
        renderAll();
    }
};

function resetItemForm() {
    elements.addItemForm.reset();
    document.getElementById('edit-item-id').value = '';
    document.getElementById('item-form-title').innerText = "إضافة منتج";
    document.getElementById('item-save-btn').innerText = "إضافة منتج";
    document.getElementById('item-cancel-edit').style.display = 'none';
}

async function updateAnalytics() {
    try {
        const res = await fetch(`/api/${state.businessId}/analytics`);
        if (res.status === 403) return handleAuthError();
        const data = await res.json();
        
        const todayRev = document.getElementById('ana-today-rev');
        const monthRev = document.getElementById('ana-month-rev');
        
        if (todayRev) todayRev.innerText = formatCurrency(data.day_rev || 0);
        if (monthRev) monthRev.innerText = formatCurrency(data.month_rev || 0);
    } catch (e) {
        console.log("Analytics Error", e);
    }
}

// Loyalty
function renderLoyaltyList(data) {
    if (!elements.loyaltyListTbody) return;
    elements.loyaltyListTbody.innerHTML = data.map(c => `
        <tr>
            <td>${c.phone}</td>
            <td>${c.stamps}</td>
            <td style="display:flex; gap:0.5rem;">
                <button onclick="updateStamps('${c.phone}', 1)">+</button>
                <button onclick="updateStamps('${c.phone}', -1)">-</button>
                <button onclick="deleteLoyaltyCard('${c.phone}')" style="background:#ef4444; color:white; border:none; border-radius:4px; cursor:pointer; padding:2px 8px;"><i data-lucide="trash-2" style="width:14px; height:14px;"></i></button>
            </td>
        </tr>
    `).join('');
    lucide.createIcons();
}

async function updateStamps(phone, delta) {
    await fetch(`/api/${state.businessId}/loyalty-update-stamps`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ phone, delta })
    });
    await fetchData();
}

window.deleteLoyaltyCard = async (phone) => {
    if(!confirm("هل أنت متأكد من إلغاء هذه البطاقة نهائياً؟")) return;
    await fetch(`/api/${state.businessId}/loyalty-delete?phone=${phone}`, {
        method: 'DELETE'
    });
    await fetchData();
};

window.saveLoyaltySettings = async () => {
    const data = {
        max_stamps: document.getElementById('loyalty-max-stamps').value,
        min_amount: document.getElementById('loyalty-min-amount').value
    };
    await fetch(`/api/${state.businessId}/loyalty-settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(data)
    });
    showToast("✅ تم حفظ الإعدادات بنجاح");
};

// Vision AI (Simplified Call)
window.extractMenuWithAI = async (input) => {
    if (!input.files[0]) return;
    
    showLoader("جاري تحليل المنيو بالذكاء الاصطناعي... يرجى الانتظار");
    
    const formData = new FormData();
    formData.append('image', input.files[0]);
    
    try {
        const res = await fetch('/api/ai/analyze-menu', { method: 'POST', body: formData });
        if (!res.ok) throw new Error("فشل تحليل الصورة");
        
        const extractedItems = await res.json();
        if (extractedItems.error) throw new Error(extractedItems.error);
        
        showLoader(`تم استخراج ${extractedItems.length} صنف. جاري الحفظ في القاعدة...`);
        
        const bulkRes = await fetch(`/api/${state.businessId}/bulk-add-items`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(extractedItems)
        });
        
        if (bulkRes.status === 403) return handleAuthError();
        
        if (bulkRes.ok) {
            showToast(`✅ تم استخراج وحفظ ${extractedItems.length} صنف بنجاح!`, "success");
            await fetchData();
            renderAll();
        } else {
            showToast("❌ فشل حفظ الأصناف المستخرجة", "error");
        }
    } catch (err) {
        console.error(err);
        showToast(`⚠️ خطأ: ${err.message}`, "error");
    } finally {
        hideLoader();
        input.value = ''; // Reset input
    }
};

// Calculator
function initCalculator() {
    const display = document.getElementById('calc-display');
    document.querySelectorAll('.calc-buttons button').forEach(btn => {
        btn.onclick = () => {
            const val = btn.innerText;
            if (val === 'C مسح') display.innerText = '0';
            else if (val === '=') {
                try { display.innerText = eval(display.innerText); } catch (e) { display.innerText = 'خطأ'; }
            } else {
                if (display.innerText === '0' || display.innerText === 'خطأ') display.innerText = val;
                else display.innerText += val;
            }
        };
    });
}

init();
