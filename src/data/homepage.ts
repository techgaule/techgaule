import type { LucideIcon } from "lucide-react";
import {
  Binary,
  Bug,
  Code2,
  FileSearch,
  Globe,
  KeyRound,
  Network,
  Puzzle,
  ShieldCheck,
  Terminal,
} from "lucide-react";

export type LearningPath = {
  title: string;
  description: string;
  icon: LucideIcon;
};

export type FeaturedChallenge = {
  name: string;
  category: string;
  difficulty: "Beginner" | "Easy" | "Medium";
  points: number;
  estimatedTime: string;
  status: string;
  description: string;
};

export type ChallengeCategory = {
  name: string;
  icon: LucideIcon;
};

export const learningPaths: LearningPath[] = [
  {
    title: "Cybersecurity Fundamentals",
    description: "Build a strong base in security concepts, online safety, and ethical practice.",
    icon: ShieldCheck,
  },
  {
    title: "Network Security",
    description: "Understand how devices communicate and how to reason about network traffic.",
    icon: Network,
  },
  {
    title: "Web Application Security",
    description: "Explore how websites work and learn to recognize common security risks.",
    icon: Globe,
  },
  {
    title: "Digital Forensics",
    description: "Follow the evidence in files, metadata, and digital traces.",
    icon: FileSearch,
  },
  {
    title: "Ethical Hacking",
    description: "Develop a responsible testing mindset in authorized learning environments.",
    icon: Bug,
  },
  {
    title: "Linux & System Security",
    description: "Get comfortable with the command line, permissions, and system fundamentals.",
    icon: Terminal,
  },
];

export const featuredChallenges: FeaturedChallenge[] = [
  {
    name: "The Hidden Message",
    category: "Cryptography",
    difficulty: "Beginner",
    points: 50,
    estimatedTime: "10 min",
    status: "Demo challenge",
    description: "A short, beginner-friendly puzzle about finding meaning in encoded text.",
  },
  {
    name: "Find the Evidence",
    category: "Digital Forensics",
    difficulty: "Easy",
    points: 100,
    estimatedTime: "20 min",
    status: "Demo challenge",
    description: "Practice looking closely at a digital artifact and following the clues.",
  },
  {
    name: "The Lost Packet",
    category: "Networking",
    difficulty: "Medium",
    points: 200,
    estimatedTime: "30 min",
    status: "Demo challenge",
    description: "Explore a network story and piece together what happened along the way.",
  },
];

export const challengeCategories: ChallengeCategory[] = [
  { name: "Web Security", icon: Code2 },
  { name: "Cryptography", icon: KeyRound },
  { name: "Networking", icon: Network },
  { name: "Digital Forensics", icon: FileSearch },
  { name: "Linux & System", icon: Terminal },
  { name: "Reverse Engineering", icon: Binary },
  { name: "Pwn", icon: Bug },
  { name: "Miscellaneous", icon: Puzzle },
];
