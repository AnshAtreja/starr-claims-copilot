import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(cleanup);

// jsdom has no layout, so nothing in it can scroll.
Element.prototype.scrollTo = () => undefined;
Element.prototype.scrollIntoView = () => undefined;
