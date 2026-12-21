const landingPage = document.querySelector('.landing-page');
const navToggle = landingPage?.querySelector('[data-nav-toggle]');
const navMenu = landingPage?.querySelector('[data-nav-menu]');

if (navToggle && navMenu) {
  const mobileLayout = window.matchMedia('(max-width: 700px)');
  const setMenuOpen = (open) => {
    navToggle.setAttribute('aria-expanded', String(open));
    landingPage.classList.toggle('is-menu-open', open);
  };

  setMenuOpen(false);
  landingPage.classList.add('has-mobile-menu');
  navToggle.addEventListener('click', () => {
    setMenuOpen(navToggle.getAttribute('aria-expanded') !== 'true');
  });

  landingPage.addEventListener('click', (event) => {
    if (navToggle.getAttribute('aria-expanded') !== 'true' || !(event.target instanceof Element)) return;

    const insideMenu = navMenu.contains(event.target);
    const followedLink = insideMenu && event.target.closest('a[href]');
    const outsideMenu = !insideMenu && !navToggle.contains(event.target);
    if (followedLink || outsideMenu) setMenuOpen(false);
  });

  landingPage.addEventListener('keydown', (event) => {
    if (event.key !== 'Escape' || navToggle.getAttribute('aria-expanded') !== 'true') return;

    setMenuOpen(false);
    navToggle.focus();
  });

  mobileLayout.addEventListener('change', (event) => {
    if (!event.matches) setMenuOpen(false);
  });
}

const revealTargets = landingPage?.querySelectorAll('[data-reveal]');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');

if (revealTargets?.length && !reducedMotion.matches && 'IntersectionObserver' in window) {
  const reveal = (target) => {
    target.classList.add('is-visible');
    observer.unobserve(target);
  };
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (entry.isIntersecting) reveal(entry.target);
    }
  });

  revealTargets.forEach((target) => observer.observe(target));
  landingPage.classList.add('has-motion');

  landingPage.addEventListener('focusin', (event) => {
    const target = event.target.closest('[data-reveal]');
    if (target) reveal(target);
  });

  reducedMotion.addEventListener('change', (event) => {
    if (!event.matches) return;
    landingPage.classList.remove('has-motion');
    observer.disconnect();
  });
}

const artboard = document.getElementById('lp-artboard');
const toggle = document.getElementById('lp-toggle-overlay');
const caption = document.getElementById('lp-stage-caption');

if (artboard && toggle) {
  const overlay = artboard.querySelector('.lp-overlay');
  const syncOverlay = () => {
    const active = toggle.checked;
    artboard.dataset.annotations = active ? 'on' : 'off';
    overlay?.setAttribute('aria-hidden', String(!active));
    if (caption) {
      caption.textContent = active
        ? 'Anotasi aktif · area pantau, garis hitung, dan ID kendaraan'
        : 'Anotasi disembunyikan';
    }
  };
  toggle.addEventListener('change', syncOverlay);
  syncOverlay();
  const control = toggle.closest('label');
  if (control) control.hidden = false;
}
