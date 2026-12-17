const navToggle = document.querySelector(".nav-toggle");
const navLinks = document.querySelector(".nav-links");

const isDecember = new Date().getMonth() === 11;
if (isDecember && !document.body.classList.contains("admin-page")) {
  document.body.classList.add("holiday-season");
  document.querySelectorAll(".holiday-greeting").forEach((greeting) => {
    greeting.hidden = false;
  });
}

if (!document.body.classList.contains("admin-page")) {
  const isLocalhost = ["localhost", "127.0.0.1", "::1"].includes(
    window.location.hostname,
  );
  if ("serviceWorker" in navigator && (window.location.protocol === "https:" || isLocalhost)) {
    navigator.serviceWorker
      .register("/service-worker.js", { updateViaCache: "none" })
      .then((registration) => {
        registration.update().catch((error) => {
          console.error("Service worker update check failed.", error);
        });
      })
      .catch((error) => {
        console.error("Service worker registration failed.", error);
      });
  }
}

const installBanner = document.querySelector("#install-banner");
const installBannerMessage = document.querySelector("#install-banner-message");
const installBannerAction = document.querySelector("#install-banner-action");
const installBannerDismiss = document.querySelector("#install-banner-dismiss");
let pendingInstallPrompt = null;

if (installBanner && installBannerMessage && installBannerAction) {
  let bannerDismissed = false;
  const isStandalone =
    window.matchMedia("(display-mode: standalone)").matches ||
    navigator.standalone === true;
  const isIos =
    /iphone|ipad|ipod/i.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);

  const showInstallBanner = (message, actionLabel) => {
    if (bannerDismissed || isStandalone) return;
    installBannerMessage.textContent = message;
    installBannerAction.textContent = actionLabel;
    installBanner.hidden = false;
  };

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    pendingInstallPrompt = event;
    showInstallBanner("Install the app for quick access on your phone.", "Install app");
  });

  window.addEventListener("appinstalled", () => {
    pendingInstallPrompt = null;
    installBanner.hidden = true;
  });

  if (isIos) {
    showInstallBanner("On iPhone: tap Share, then Add to Home Screen.", "How to install");
  }

  installBannerAction.addEventListener("click", async () => {
    if (pendingInstallPrompt) {
      const installEvent = pendingInstallPrompt;
      pendingInstallPrompt = null;
      try {
        await installEvent.prompt();
        await installEvent.userChoice;
        installBanner.hidden = true;
      } catch (error) {
        console.error("The install prompt could not be opened.", error);
        installBannerMessage.textContent =
          "The install prompt could not open. Use the chatbot for installation steps.";
        installBannerAction.textContent = "Close";
      }
      return;
    }

    if (isIos) {
      installBannerMessage.textContent =
        "In Safari, tap Share ⬆️, scroll down, choose “Add to Home Screen”, then tap Add.";
    } else if (installBannerAction.textContent === "Close") {
      installBanner.hidden = true;
    }
  });

  installBannerDismiss?.addEventListener("click", () => {
    bannerDismissed = true;
    installBanner.hidden = true;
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
let loadedMembers = [];
const memberDialog = document.querySelector(".member-dialog");
const memberGrid = document.querySelector(".members-grid");
const memberSearch = document.querySelector("#member-search");
const chartPeriod = document.querySelector("#chart-period");
const publicDataError = document.querySelector("#public-data-error");
const publicDataErrorMessage = document.querySelector(
  "#public-data-error-message",
);
const publicDataRetry = document.querySelector("#public-data-retry");

function setText(selector, value) {
  const element = document.querySelector(selector);
  if (element) element.textContent = value;
}

function showPublicDataError(message) {
  if (publicDataError && publicDataErrorMessage) {
    publicDataErrorMessage.textContent = message;
    publicDataError.hidden = false;
  }
  if (memberGrid?.getAttribute("aria-busy") === "true") {
    const unavailable = document.createElement("p");
    unavailable.textContent = "Member records are temporarily unavailable.";
    memberGrid.replaceChildren(unavailable);
    memberGrid.setAttribute("aria-busy", "false");
    setText("#member-search-status", unavailable.textContent);
  }
  const homeGrid = document.querySelector("#home-member-grid");
  if (homeGrid?.getAttribute("aria-busy") === "true") {
    homeGrid.replaceChildren();
    homeGrid.setAttribute("aria-busy", "false");
    const loadingMessage = document.querySelector("#home-members-loading");
    if (loadingMessage) {
      loadingMessage.textContent =
        "Member highlights are temporarily unavailable.";
    }
  }
  if (!publicData) {
    setText("#monthly-per-member", "Unavailable");
    setText("#monthly-group-total", "Unavailable");
    setText("#individual-contributions-total", "Unavailable");
    setText("#contribution-target", "Unavailable");
  }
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
    showMemberDetails(member.id);
  });
}

function showMemberDetails(memberId) {
  if (!memberDialog) return;
  const member = loadedMembers.find(
    (candidate) => String(candidate.id) === String(memberId),
  );
  if (!member) return;
  memberDialog.dataset.memberId = member.id;
  memberDialog.style.setProperty("--member-accent", member.accentColor);
  setText("#member-dialog-name", member.name);
  setText(
    "#member-monthly-table-banking",
    formatShillings(publicData?.summary.monthlyContribution ?? 0),
  );
  setText(
    "#member-individual-contribution",
    formatShillings(member.individualContribution ?? member.savings ?? 0),
  );
  if (!memberDialog.open) memberDialog.showModal();
}

if (memberDialog) {
  memberDialog.addEventListener("click", (event) => {
    if (event.target === memberDialog) memberDialog.close();
  });
}

function renderMembers(members) {
  if (!memberGrid) return;
  const status = document.querySelector("#member-search-status");
  if (members.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No members yet.";
    memberGrid.replaceChildren(empty);
    memberGrid.setAttribute("aria-busy", "false");
    if (status) status.textContent = empty.textContent;
    return;
  }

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

    const details = document.createElement("span");
    details.className = "member-item-details";
    details.append(name);

    const finances = document.createElement("span");
    finances.className = "member-item-finances";
    const metrics = [
      [
        "Monthly table banking",
        publicData?.summary.monthlyContribution ?? 0,
      ],
      [
        "Individual contribution",
        member.individualContribution ?? member.savings ?? 0,
      ],
    ];
    metrics.forEach(([labelText, amount]) => {
      const metric = document.createElement("span");
      metric.className = "member-item-metric";
      const label = document.createElement("span");
      label.textContent = labelText;
      const value = document.createElement("strong");
      value.textContent = formatShillings(amount);
      metric.append(label, value);
      finances.append(metric);
    });
    details.append(finances);

    button.append(avatar, details);
    bindMemberButton(button, member);
    fragment.append(button);
  });
  memberGrid.replaceChildren(fragment);
  memberGrid.setAttribute("aria-busy", "false");
  reveal(memberGrid.querySelectorAll(".member-item"));
  filterMembers();
}

function filterMembers() {
  if (!memberGrid) return;
  const query = memberSearch?.value.trim().toLocaleLowerCase() ?? "";
  const members = [...memberGrid.querySelectorAll(".member-item")];
  if (memberGrid.getAttribute("aria-busy") === "true") return;
  let visibleCount = 0;
  members.forEach((member) => {
    const matches = member.textContent.toLocaleLowerCase().includes(query);
    member.hidden = !matches;
    if (matches) visibleCount += 1;
  });
  const status = document.querySelector("#member-search-status");
  if (status) {
    status.textContent =
      members.length === 0
        ? "No members yet."
        : visibleCount === 0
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
  const rsvpForm = document.querySelector("#rsvp-form");
  if (!meeting) {
    setText("#meeting-year", "Not scheduled");
    setText("#meeting-host", "Not announced");
    setText("#meeting-host-role", "Not announced");
    setText("#meeting-group-name", "Not announced");
    setText("#meeting-group-description", "No meeting details available yet.");
    setText("#meeting-location", "Not announced");
    setText("#meeting-date", "Not scheduled");
    const rsvpYear = document.querySelector("#rsvp-year");
    if (rsvpYear) rsvpYear.value = "";
    rsvpForm?.querySelectorAll("input, select, textarea, button").forEach((control) => {
      control.disabled = true;
    });
    const rsvpStatus = document.querySelector("#rsvp-status");
    if (rsvpStatus) {
      rsvpStatus.textContent = "RSVPs will open when a meeting is scheduled.";
    }
    return;
  }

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
  rsvpForm?.querySelectorAll("input, select, textarea, button").forEach((control) => {
    control.disabled = false;
  });
  const rsvpStatus = document.querySelector("#rsvp-status");
  if (rsvpStatus?.textContent === "RSVPs will open when a meeting is scheduled.") {
    rsvpStatus.textContent = "";
  }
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
  if (meetings.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "No meetings recorded yet.";
    fragment.append(empty);
  }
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

  if (members.length === 0) {
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "No members yet.";
    fragment.append(empty);
  }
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

function renderRsvpAttendees(attendees) {
  const attendeeList = document.querySelector("#rsvp-attendee-list");
  if (!attendeeList) return;

  const names = Array.isArray(attendees)
    ? attendees
    : ["Attendee names are temporarily unavailable."];
  const fragment = document.createDocumentFragment();
  if (names.length === 0) {
    const emptyState = document.createElement("li");
    emptyState.textContent = "No confirmed attendees yet.";
    fragment.append(emptyState);
  } else {
    names.forEach((name) => {
      const item = document.createElement("li");
      item.textContent = name;
      fragment.append(item);
    });
  }
  attendeeList.replaceChildren(fragment);
}

function beginFormSubmit(form, submitter) {
  if (form.dataset.submitting === "true") return false;
  form.dataset.submitting = "true";
  form.setAttribute("aria-busy", "true");
  const button =
    submitter instanceof HTMLButtonElement
      ? submitter
      : form.querySelector('button[type="submit"], input[type="submit"]');
  if (button) {
    form._pendingSubmitButton = button;
    form._pendingSubmitButtonWasDisabled = button.disabled;
    button.disabled = true;
  }
  return true;
}

function endFormSubmit(form) {
  form.dataset.submitting = "false";
  form.removeAttribute("aria-busy");
  if (form._pendingSubmitButton) {
    form._pendingSubmitButton.disabled = form._pendingSubmitButtonWasDisabled;
    form._pendingSubmitButton = null;
  }
}

document.addEventListener(
  "submit",
  (event) => {
    const form = event.target;
    if (
      !(form instanceof HTMLFormElement) ||
      form.matches(".chatbot-form") ||
      form.method === "dialog"
    ) {
      return;
    }
    if (!beginFormSubmit(form, event.submitter)) event.preventDefault();
  },
  true,
);

document.addEventListener("focusin", (event) => {
  if (event.target.closest("form")) {
    document.body.classList.add("form-is-active");
  }
});
document.addEventListener("focusout", (event) => {
  if (
    event.target.closest("form") &&
    !(
      event.relatedTarget instanceof Element &&
      event.relatedTarget.closest("form")
    )
  ) {
    document.body.classList.remove("form-is-active");
  }
});

const submitButtons = document.querySelectorAll(
  'form button[type="submit"], form input[type="submit"]',
);
if ("IntersectionObserver" in window && submitButtons.length > 0) {
  const visibleSubmitButtons = new Set();
  const submitButtonObserver = new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) visibleSubmitButtons.add(entry.target);
      else visibleSubmitButtons.delete(entry.target);
    });
    document.body.classList.toggle(
      "form-submit-visible",
      visibleSubmitButtons.size > 0,
    );
  });
  submitButtons.forEach((button) => submitButtonObserver.observe(button));
}

function renderPublicData(data) {
  publicData = data;
  loadedMembers = data.members;
  window.investorsPublicData = data;
  document.dispatchEvent(
    new CustomEvent("investors:public-data", { detail: data }),
  );
  const summary = data.summary;
  setText("#monthly-per-member", formatShillings(summary.monthlyContribution));
  setText("#monthly-group-total", formatShillings(summary.monthlyGroupTotal));
  setText(
    "#individual-contributions-total",
    formatShillings(summary.totalIndividualContributions ?? 0),
  );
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
  renderRsvpAttendees(data.rsvpAttendees);
  const liveStatus = document.querySelector("#contribution-live-status");
  if (liveStatus) liveStatus.textContent = "Live contribution data loaded.";
  if (publicDataError) publicDataError.hidden = true;
}

function renderPublicSummary(data) {
  loadedMembers = data.members;
  const summary = {
    monthlyContribution: data.monthlyContributionPerMember,
    monthlyGroupTotal: data.monthlyGroupTotal,
    totalContributions: data.totalContributions,
    totalTableBanking: data.totalTableBanking ?? data.totalContributions,
    totalIndividualContributions: data.totalIndividualContributions ?? 0,
    combinedGroupTotal:
      data.combinedGroupTotal ??
      (data.totalTableBanking ?? data.totalContributions ?? 0) +
        (data.totalIndividualContributions ?? 0),
    throughMonth: data.throughMonth,
    months: data.months,
  };
  publicData = { ...publicData, members: data.members, summary };
  setText("#monthly-per-member", formatShillings(summary.monthlyContribution));
  setText("#monthly-group-total", formatShillings(summary.monthlyGroupTotal));
  setText(
    "#individual-contributions-total",
    formatShillings(summary.totalIndividualContributions),
  );
  setText("#contribution-target", formatShillings(data.groupTarget));
  const contributionNote = document.querySelector(".contribution-note");
  if (contributionNote) {
    contributionNote.textContent =
      `Totals reflect recorded contributions from ${data.members.length} members` +
      (summary.throughMonth
        ? ` through ${formatMonth(summary.throughMonth)}.`
        : ".");
  }
  renderMembers(data.members);
  renderChart(summary.months);

  if (memberDialog?.open) {
    const activeMember = data.members.find(
      (member) => String(member.id) === memberDialog.dataset.memberId,
    );
    if (activeMember) showMemberDetails(activeMember.id);
    else memberDialog.close();
  }

  const liveStatus = document.querySelector("#contribution-live-status");
  if (liveStatus) {
    const checkedAt = new Date(data.checkedAt);
    const ageSeconds = (Date.now() - checkedAt.getTime()) / 1000;
    liveStatus.textContent =
      ageSeconds < 60
        ? "Updated just now"
        : `Updated ${checkedAt.toLocaleTimeString([], {
            hour: "2-digit",
            minute: "2-digit",
          })}`;
  }
}

const publicMemberDashboard = Boolean(memberGrid);
let publicSummaryTimer = null;
let publicSummaryRequestInFlight = false;

async function refreshPublicSummary() {
  if (!publicMemberDashboard || document.visibilityState === "hidden" ||
      publicSummaryRequestInFlight) return;
  publicSummaryRequestInFlight = true;
  try {
    const response = await fetch("/api/public-summary", { cache: "no-store" });
    if (!response.ok) throw new Error("Live contribution data is unavailable.");
    renderPublicSummary(await response.json());
    document.body.classList.remove("is-offline");
  } catch {
    const liveStatus = document.querySelector("#contribution-live-status");
    if (liveStatus) {
      liveStatus.textContent = navigator.onLine
        ? "Live data unavailable — showing the last loaded figures."
        : "Offline — showing the last loaded figures.";
    }
    showPublicDataError(
      "Live contribution data is temporarily unavailable. Retry to try again.",
    );
  } finally {
    publicSummaryRequestInFlight = false;
  }
}

function startPublicSummaryPolling({ refreshImmediately = true } = {}) {
  if (!publicMemberDashboard || document.visibilityState === "hidden") return;
  window.clearInterval(publicSummaryTimer);
  if (refreshImmediately) refreshPublicSummary();
  publicSummaryTimer = window.setInterval(refreshPublicSummary, 15000);
}

if (publicMemberDashboard) {
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") {
      window.clearInterval(publicSummaryTimer);
    } else {
      startPublicSummaryPolling();
    }
  });
  window.addEventListener("focus", refreshPublicSummary);
  window.addEventListener("online", refreshPublicSummary);
  window.addEventListener("offline", () => {
    const liveStatus = document.querySelector("#contribution-live-status");
    if (liveStatus) {
      liveStatus.textContent = "Offline — showing the last loaded figures.";
    }
  });
}

async function loadPublicData() {
  try {
    const [response, summaryResponse] = await Promise.all([
      fetch("/api/public-data", { cache: "no-store" }),
      publicMemberDashboard
        ? fetch("/api/public-summary", { cache: "no-store" }).catch(() => null)
        : Promise.resolve(null),
    ]);
    if (!response.ok) throw new Error("Unable to load public group data.");
    const [data, summary] = await Promise.all([
      response.json(),
      summaryResponse?.ok ? summaryResponse.json() : Promise.resolve(null),
    ]);
    renderPublicData(data);
    if (summary) renderPublicSummary(summary);
    return data;
  } catch {
    showPublicDataError(
      "Group information is temporarily unavailable. Retry to try again.",
    );
    return null;
  }
}

let publicDataRequest = loadPublicData();
if (publicMemberDashboard) {
  publicDataRequest.then(() => {
    startPublicSummaryPolling({ refreshImmediately: false });
  });
}

if (publicDataRetry) {
  publicDataRetry.addEventListener("click", async () => {
    publicDataRetry.disabled = true;
    publicDataRetry.textContent = "Retrying…";
    publicDataRequest = loadPublicData();
    await publicDataRequest;
    publicDataRetry.disabled = false;
    publicDataRetry.textContent = "Retry";
  });
}

async function submitJsonForm(form, endpoint, statusElement) {
  if (form.dataset.submitting !== "true" && !beginFormSubmit(form)) return;
  statusElement.textContent = "Sending…";
  statusElement.setAttribute("role", "status");
  statusElement.setAttribute("aria-live", "polite");
  statusElement.classList.remove("is-error", "is-success");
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
    statusElement.classList.add("is-success");
    form.reset();
    if (form.id === "rsvp-form" && publicData?.meeting) {
      document.querySelector("#rsvp-year").value = publicData.meeting.year;
    }
    statusElement.scrollIntoView({
      block: "nearest",
      behavior: prefersReducedMotion ? "auto" : "smooth",
    });
  } catch (error) {
    statusElement.textContent = error.message;
    statusElement.classList.add("is-error");
    statusElement.setAttribute("role", "alert");
    statusElement.setAttribute("aria-live", "assertive");
    statusElement.scrollIntoView({
      block: "nearest",
      behavior: prefersReducedMotion ? "auto" : "smooth",
    });
  } finally {
    endFormSubmit(form);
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
    chatbotScript.src = "/chatbot.js?v=3";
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

document.querySelectorAll(".flash").forEach((message) => {
  message.scrollIntoView({
    block: "nearest",
    behavior: prefersReducedMotion ? "auto" : "smooth",
  });
});
