---
title: "A Data Centre Engineer's Python Automation Notes: From Watching Videos to a Working Project"
date: 2026-12-03T08:20:00+08:00
draft: false
newcomer: true
weight: 5
seriesLabel: "Start Here #5"
author: "NOC Engineer in Singapore"
description: "How a Singapore data centre NOC engineer turns saved videos into Obsidian PARA notes and working automation tools — including a server status polling and auto-ticketing example."
summary: "My real learning and automation flow: Douyin/Bilibili → Telegram → Obsidian (PARA) → AI digestion → working small tools, with a desensitised server status polling + auto-ticketing example."
categories: ["Cloud & DevOps"]
tags: ["Python", "Automation", "Cloud Path", "Data Center"]
cover:
  image: "/images/covers/n5-python-en.png"
  alt: "A Data Centre Engineer's Python Automation Notes: From Watching Videos to a Working Project"
---

People ask me: as a data centre engineer, what's the point of knowing how to code?

My answer is: it's not about writing difficult programs. It's about turning something you do every day into a tool you write once and keep using.

This is how I learn, and how I work.

## My flow: Douyin / Bilibili → Telegram → Obsidian → AI → Note → Project

**Step 1: When I see good material, save it first**

When I see a good tech video or tutorial on Douyin or Bilibili, I don't rush to finish watching it. I save it first. Save it when you see it, or you'll lose it.

**Step 2: Use Telegram as a transfer station**

I send what I saved to Telegram first. Telegram is my inbox. I can send from my phone or my computer, and deal with it when I have time, without interrupting what I'm doing now.

**Step 3: Into Obsidian**

From Telegram, it goes into Obsidian. Obsidian is my second brain. All my notes and material live here.

**Step 4: Let AI digest it first**

Once the material is in Obsidian, I let AI digest it and generate a note. I'm not letting AI learn for me. I'm letting AI make long things short and messy things organised first, then I read it again and rewrite it in my own words.

**Step 5: Build a project from my own idea**

Once I understand the note, I can build a project from my own idea. Not copying a tutorial, but changing it into something I can actually use at work. For example, an inspection script, or a tool for organising tickets. Change it a bit, and it works in the data hall.

## Why I use PARA

My Obsidian is organised in PARA format:

- **Projects:** things I'm working on now, with a deadline
- **Areas:** things I always have to maintain, like data centre operations or CCNA study
- **Resources:** material I might use later — tutorials, videos, articles all go here
- **Archives:** things that are done and no longer active. They go here, not deleted.

The benefit is: when I look for something, I don't have to remember what it was called. I just have to remember which category it belongs to, and I can find it. What I learned doesn't get lost, and projects I did don't sink to the bottom.

## One line for zero-experience you

Knowing how to code doesn't mean you have to become a programmer. It means you have one more tool than other people in the data hall.

Save the videos you watch every day, digest them, turn them into a small project you can use. After three months, you won't just have a resume. You'll have things you can actually show.

## A real example: server status polling + automatic ticketing

This is a small tool I built myself. It uses fake data only. Real data-centre data, IPs and hostnames are never published.

It does three simple things:

1. **Keep polling server status:** it regularly fetches server status and checks for anything abnormal
2. **Create a ticket automatically when it finds a problem:** once it finds a problem, no one has to watch it — the system creates a ticket automatically and writes the problem down clearly
3. **Engineers can pick up tickets themselves:** once the ticket is created, engineers look at it themselves and take it. No one has to wait to be assigned.

Before, a person watched the monitoring, found a problem, and created a ticket by hand. Now the machine watches first, and people only handle the real problems. The time saved can go into learning something else.

The data is fake. The thinking is real. A zero-experience newcomer can start from a small tool like this too: get it running first, then add features slowly.

---

- Related guides: [Start Here](/start-here/) · [iDRAC 9 & HPE iLO Redfish REST API Tutorial](/posts/idrac-9-rest-api-tutorial/)
- Want the full kit or 1-on-1 help? [90-Day Entry Plan](/90-day-plan/) · [1-on-1 Consult](/consult/)
