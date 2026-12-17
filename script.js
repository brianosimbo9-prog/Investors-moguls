const navToggle = document.querySelector(".nav-toggle");
const navLinks = document.querySelector(".nav-links");

const isDecember = new Date().getMonth() === 11;
if (isDecember && !document.body.classList.contains("admin-page")) {
  document.body.classList.add("holiday-season");
  document.querySelectorAll(".holiday-greeting").forEach((greeting) => {
    greeting.hidden = false;
  });
}

if (navToggle && navLinks) {
  const setNavigationOpen = (isOpen) => {
    navLinks.classList.toggle("open", isOpen);
    navToggle.setAttribute("aria-expanded", String(isOpen));
    navToggle.setAttribute(
      "aria-label",
      isOpen ? "Close site navigation" : "Open site navigation",
    );
  };

  navToggle.addEventListener("click", () => {
    const isOpen = navLinks.classList.toggle("open");
    setNavigationOpen(isOpen);
  });

  navLinks.querySelectorAll("a").forEach((link) => {
    link.addEventListener("click", () => {
      setNavigationOpen(false);
    });
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && navLinks.classList.contains("open")) {
      setNavigationOpen(false);
      navToggle.focus();
    }
  });

  document.addEventListener("click", (event) => {
    if (
      navLinks.classList.contains("open") &&
      !navLinks.contains(event.target) &&
      !navToggle.contains(event.target)
    ) {
      setNavigationOpen(false);
    }
  });
}

const siteHeader = document.querySelector(".site-header");
if (siteHeader?.closest(".home-page")) {
  const updateHeaderOnScroll = () => {
    siteHeader.classList.toggle("is-scrolled", window.scrollY > 12);
  };
  updateHeaderOnScroll();
  window.addEventListener("scroll", updateHeaderOnScroll, { passive: true });
}

const formatShillings = (amount) =>
  `Sh. ${new Intl.NumberFormat("en-KE", {
    maximumFractionDigits: 0,
  }).format(amount ?? 0)}`;

const prefersReducedMotion = window.matchMedia(
  "(prefers-reduced-motion: reduce)",
).matches;
const revealObserver =
  !prefersReducedMotion && "IntersectionObserver" in window
    ? new IntersectionObserver(
        (entries, observer) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              entry.target.classList.add("is-visible");
              observer.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.12 },
      )
    : null;

function reveal(elements) {
  if (!revealObserver) return;
  elements.forEach((element) => {
    element.classList.add("reveal");
    revealObserver.observe(element);
  });
}

if (!document.body.classList.contains("home-page")) {
  reveal(
    document.querySelectorAll(
      ".hero-copy, .hero-card, .section-heading, .purpose-card, .annual-copy, .meeting-card, .official-card, .contribution-stat, .contribution-chart-card, .member-item, .payment-card, .announcement-card, .rsvp-form, .contact-copy, .contact-form",
    ),
  );
}

let publicData = null;
const memberDialog = document.querySelector(".member-dialog");
const memberGrid = document.querySelector(".members-grid");
const memberSearch = document.querySelector("#member-search");
const chartPeriod = document.querySelector("#chart-period");

function setText(selector, value) {
  const element = document.querySelector(selector);
  if (element) element.textContent = value;
}

function formatMonth(month) {
  if (!month) return "Latest recorded month not available";
  const [year, monthNumber] = month.split("-").map(Number);
  return new Intl.DateTimeFormat("en", { month: "short", year: "numeric" }).format(
    new Date(year, monthNumber - 1, 1),
  );
}

function formatLongDate(value) {
  const [year, month, day] = value.slice(0, 10).split("-").map(Number);
  return new Intl.DateTimeFormat("en", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }).format(new Date(year, month - 1, day));
}

function bindMemberButton(button, member) {
  button.addEventListener("click", () => {
    if (!memberDialog) return;
    memberDialog.style.setProperty("--member-accent", member.accentColor);
    setText("#member-dialog-name", member.name);
    setText(
      "#member-individual-savings",
      member.savings === null ? "Not provided" : formatShillings(member.savings),
    );
    setText(
      "#member-monthly-contribution",
      formatShillings(publicData?.summary.monthlyContribution ?? 5000),
    );
    setText(
      "#member-total-contribution",
      formatShillings(member.contributed ?? 0),
    );
    setText(
      "#member-contribution-period",
      `Table banking through ${formatMonth(publicData?.summary.throughMonth)}`,
    );
    memberDialog.showModal();
  });
}

if (memberDialog) {
  document.querySelectorAll(".member-item").forEach((button) => {
    bindMemberButton(button, {
      name: button.dataset.memberName,
      savings:
        button.dataset.savings === "" ? null : Number(button.dataset.savings),
      contributed: 0,
      accentColor: getComputedStyle(button)
        .getPropertyValue("--member-accent")
        .trim(),
    });
  });

  memberDialog.addEventListener("click", (event) => {
    if (event.target === memberDialog) memberDialog.close();
  });
}

function renderMembers(members) {
  if (!memberGrid) return;
  const fragment = document.createDocumentFragment();
  members.forEach((member) => {
    const button = document.createElement("button");
    button.className = "member-item";
    button.type = "button";
    button.dataset.memberName = member.name;
    button.style.setProperty("--member-accent", member.accentColor);

    const avatar = document.createElement("span");
    avatar.className = "member-avatar";
    avatar.textContent = member.initials;

    const name = document.createElement("strong");
    name.textContent = member.name;

    button.append(avatar, name);
    bindMemberButton(button, member);
    fragment.append(button);
  });
  memberGrid.replaceChildren(fragment);
  reveal(memberGrid.querySelectorAll(".member-item"));
  filterMembers();
}

function filterMembers() {
  if (!memberGrid) return;
  const query = memberSearch?.value.trim().toLocaleLowerCase() ?? "";
  const members = [...memberGrid.querySelectorAll(".member-item")];
  let visibleCount = 0;
  members.forEach((member) => {
    const matches = member.textContent.toLocaleLowerCase().includes(query);
    member.hidden = !matches;
    if (matches) visibleCount += 1;
  });
  const status = document.querySelector("#member-search-status");
  if (status) {
    status.textContent =
      visibleCount === 0
        ? `No members match “${memberSearch.value.trim()}”.`
        : query
          ? `Showing ${visibleCount} of ${members.length} members.`
          : `Showing all ${members.length} members.`;
  }
}

memberSearch?.addEventListener("input", filterMembers);
filterMembers();

function renderChart(months) {
  const chart = document.querySelector("#contribution-chart");
  if (!chart) return;

  const selectedPeriod = chartPeriod?.value ?? "12";
  const visibleMonths =
    selectedPeriod === "all"
      ? months
      : months.slice(-Number(selectedPeriod));
  const maxTotal = Math.max(...visibleMonths.map((entry) => entry.total), 0);
  chart.replaceChildren();

  if (visibleMonths.length === 0) {
    chart.textContent = "No contribution records yet.";
    return;
  }

  visibleMonths.forEach((entry) => {
    const item = document.createElement("div");
    item.className = "chart-bar-item";
    item.title = `${formatMonth(entry.month)}: ${formatShillings(entry.total)}`;

    const total = document.createElement("span");
    total.className = "chart-bar-total";
    total.textContent = formatShillings(entry.total);

    const track = document.createElement("div");
    track.className = "chart-bar-track";
    const bar = document.createElement("div");
    bar.className = "chart-bar";
    bar.style.height =
      maxTotal > 0 ? `${Math.max((entry.total / maxTotal) * 100, 2)}%` : "0%";
    track.append(bar);

    const label = document.createElement("span");
    label.className = "chart-bar-label";
    label.textContent = formatMonth(entry.month);

    item.append(total, track, label);
    chart.append(item);
  });
  setText(
    "#chart-status",
    `Showing ${visibleMonths.length} month${visibleMonths.length === 1 ? "" : "s"}.`,
  );
}

function renderAnnouncements(announcements, meeting) {
  const list = document.querySelector("#announcements-list");
  if (!list) return;
  if (announcements.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No announcements yet. Check back for group updates.";
    list.replaceChildren(empty);
    return;
  }

  const fragment = document.createDocumentFragment();
  announcements.forEach((announcement) => {
    const card = document.createElement("article");
    card.className = "announcement-card";
    const title = document.createElement("h3");
    title.textContent = announcement.title;
    const body = document.createElement("p");
    const isMeetingDateAnnouncement =
      announcement.title === "Annual meeting date";
    body.textContent =
      isMeetingDateAnnouncement && meeting
        ? `The annual meeting will take place on ${
            meeting.meeting_date
              ? formatLongDate(meeting.meeting_date)
              : "a date to be announced"
          }${meeting.location ? ` in ${meeting.location}` : ""}.`
        : announcement.body;
    const dateLabel = document.createElement("time");
    if (isMeetingDateAnnouncement && meeting?.meeting_date) {
      dateLabel.dateTime = meeting.meeting_date;
      dateLabel.textContent = `Meeting date: ${formatLongDate(meeting.meeting_date)}`;
    } else {
      const postedDate = new Date(
        `${announcement.created_at.replace(" ", "T")}Z`,
      );
      dateLabel.dateTime = announcement.created_at;
      dateLabel.textContent = `Posted ${postedDate.toLocaleDateString("en", {
        day: "numeric",
        month: "long",
        year: "numeric",
      })}`;
    }
    card.append(title, body, dateLabel);
    fragment.append(card);
  });
  list.replaceChildren(fragment);
  reveal(list.querySelectorAll(".announcement-card"));
}

function renderMeeting(meeting) {
  if (!meeting) return;
  setText("#meeting-year", meeting.year);
  setText("#meeting-host", meeting.host);
  setText("#meeting-host-role", meeting.host_role);
  setText("#meeting-group-name", meeting.group_name);
  setText("#meeting-group-description", meeting.group_description);
  setText("#meeting-location", meeting.location);
  const meetingDate = meeting.meeting_date
    ? formatLongDate(meeting.meeting_date)
    : "Date to be announced";
  setText("#meeting-date", meetingDate);
  const rsvpYear = document.querySelector("#rsvp-year");
  if (rsvpYear) rsvpYear.value = meeting.year;
}

function renderMeetingHistory(meetings) {
  const history = document.querySelector("#meeting-history");
  if (!history) return;
  const fragment = document.createDocumentFragment();
  meetings.forEach((meeting) => {
    const item = document.createElement("li");
    item.textContent = `${meeting.year} · ${meeting.location}`;
    fragment.append(item);
  });
  history.replaceChildren(fragment);
}

function renderHomeMembers(members) {
  const grid = document.querySelector("#home-member-grid");
  if (!grid) return;

  const fragment = document.createDocumentFragment();
  members.slice(0, 4).forEach((member) => {
    const card = document.createElement("a");
    card.className = "home-member-card";
    card.href = "/members/";
    card.setAttribute("aria-label", `View ${member.name} on the Members page`);

    const initials = document.createElement("span");
    initials.className = "home-member-initials";
    initials.setAttribute("aria-hidden", "true");
    initials.textContent = member.initials;

    const name = document.createElement("strong");
    name.textContent = member.name;

    const label = document.createElement("span");
    label.className = "home-member-label";
    label.textContent = "INVESTORS member";

    card.append(initials, name, label);
    fragment.append(card);
  });

  grid.replaceChildren(fragment);
  grid.setAttribute("aria-busy", "false");
  const loadingMessage = document.querySelector("#home-members-loading");
  if (loadingMessage) loadingMessage.hidden = true;
}

function renderHomeStats(memberCount) {
  const values = {
    members: memberCount,
    pillars: 3,
    founded: 2025,
  };

  Object.entries(values).forEach(([name, value]) => {
    const stat = document.querySelector(`[data-stat-count="${name}"]`);
    if (!stat) return;
    stat.setAttribute("aria-label", String(value));
    stat.style.setProperty("--home-count-target", value);
    stat.classList.add("is-counting");
  });
}

function renderPublicData(data) {
  publicData = data;
  window.investorsPublicData = data;
  document.dispatchEvent(
    new CustomEvent("investors:public-data", { detail: data }),
  );
  const summary = data.summary;
  setText("#monthly-per-member", formatShillings(summary.monthlyContribution));
  setText("#monthly-group-total", formatShillings(summary.monthlyGroupTotal));
  setText("#total-group-contributions", formatShillings(summary.totalContributions));
  const contributionNote = document.querySelector(".contribution-note");
  if (contributionNote) {
    contributionNote.textContent =
      `Contribution records through ${formatMonth(summary.throughMonth)}. ` +
      "Totals reflect entries currently recorded by the group.";
  }
  renderMembers(data.members);
  renderChart(summary.months);
  renderMeeting(data.meeting);
  renderMeetingHistory(data.meetings);
  renderAnnouncements(data.announcements, data.meeting);
  renderHomeMembers(data.members);
  renderHomeStats(data.members.length);
}

const publicDataRequest = fetch("/api/public-data")
  .then((response) => {
    if (!response.ok) throw new Error("Unable to load public group data.");
    return response.json();
  })
  .then(renderPublicData)
  .catch(() => {
    const error = document.querySelector("#public-data-error");
    if (error) {
      error.hidden = false;
      error.textContent =
        "Some live group information could not be loaded. Please refresh the page.";
    }
  });

async function submitJsonForm(form, endpoint, statusElement) {
  statusElement.textContent = "Sending…";
  try {
    await publicDataRequest;
    const tokenResponse = publicData?.csrfToken
      ? { csrfToken: publicData.csrfToken }
      : await fetch("/api/csrf").then((response) => response.json());
    const formData = Object.fromEntries(new FormData(form).entries());
    const response = await fetch(endpoint, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": tokenResponse.csrfToken,
      },
      body: JSON.stringify(formData),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The request could not be completed.");
    statusElement.textContent = result.message;
    form.reset();
    if (form.id === "rsvp-form" && publicData?.meeting) {
      document.querySelector("#rsvp-year").value = publicData.meeting.year;
    }
  } catch (error) {
    statusElement.textContent = error.message;
  }
}

const rsvpForm = document.querySelector("#rsvp-form");
if (rsvpForm) {
  rsvpForm.addEventListener("submit", (event) => {
    event.preventDefault();
    submitJsonForm(
      rsvpForm,
      "/api/rsvp",
      document.querySelector("#rsvp-status"),
    );
  });
}

const contactForm = document.querySelector("#contact-form");
if (contactForm) {
  contactForm.addEventListener("submit", (event) => {
    event.preventDefault();
    submitJsonForm(
      contactForm,
      "/api/contact",
      document.querySelector("#contact-status"),
    );
  });
}

if (chartPeriod) {
  chartPeriod.addEventListener("change", () => {
    if (publicData) renderChart(publicData.summary.months);
  });
}

if (!document.body.classList.contains("admin-page")) {
  const loadChatbot = () => {
    const chatbotScript = document.createElement("script");
    chatbotScript.src = "/chatbot.js";
    chatbotScript.async = true;
    chatbotScript.addEventListener("error", () => {
      console.error("The chatbot could not be loaded.");
    });
    document.head.append(chatbotScript);
  };

  const scheduleChatbotLoad = () => {
    if ("requestIdleCallback" in window) {
      window.requestIdleCallback(loadChatbot, { timeout: 1500 });
    } else {
      window.setTimeout(loadChatbot, 300);
    }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", scheduleChatbotLoad, {
      once: true,
    });
  } else {
    scheduleChatbotLoad();
  }
}
