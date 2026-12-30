#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
#import <Carbon/Carbon.h>

static pid_t focusedDevin(void) {
    NSRunningApplication *app = NSWorkspace.sharedWorkspace.frontmostApplication;
    if (![app.bundleIdentifier isEqual:@"com.exafunction.windsurf"] ||
        ![app.bundleURL.lastPathComponent isEqual:@"Devin.app"]) return 0;
    pid_t pid = app.processIdentifier;
    AXUIElementRef target = AXUIElementCreateApplication(pid);
    AXUIElementSetMessagingTimeout(target, 0.15);
    CFTypeRef front = NULL;
    AXUIElementCopyAttributeValue(target, kAXFrontmostAttribute, &front);
    CFRelease(target);
    return [CFBridgingRelease(front) boolValue] ? pid : 0;
}

static const char *press(const char *action, long long timeMs, BOOL check) {
    BOOL reverse = !strcmp(action, "shiftTab");
    BOOL enter = !strcmp(action, "enter");
    if (!reverse && !enter && strcmp(action, "tab")) return "Invalid action";
    pid_t pid = focusedDevin();
    if (pid <= 0) return "Ignored outside Devin";
    double age = NSDate.date.timeIntervalSince1970 * 1000 - timeMs;
    if (age < -10 || age > 500) return "Ignored stale input";
    CGKeyCode key = enter ? kVK_Return : kVK_Tab;
    CGEventFlags flags = reverse ? kCGEventFlagMaskShift : 0;
    CGEventRef down = CGEventCreateKeyboardEvent(NULL, key, true);
    CGEventRef up = CGEventCreateKeyboardEvent(NULL, key, false);
    if (!down || !up) {
        if (down) CFRelease(down);
        if (up) CFRelease(up);
        return "Could not create key events";
    }
    CGEventSetFlags(down, flags);
    CGEventSetFlags(up, flags);
    if (!check) {
        CGEventPostToPid(pid, down);
        CGEventPostToPid(pid, up);
    }
    CFRelease(down);
    CFRelease(up);
    return reverse ? "Shift+Tab" : enter ? "Enter" : "Tab";
}

static void movePointer(long long timeMs, double dx, double dy, BOOL check) {
    double age = NSDate.date.timeIntervalSince1970 * 1000 - timeMs;
    if (age < -10 || age > 120 || !isfinite(dx) || !isfinite(dy) || fabs(dx) > 45 || fabs(dy) > 45) return;
    CGEventRef current = CGEventCreate(NULL);
    if (!current) return;
    CGPoint point = CGEventGetLocation(current);
    CFRelease(current);
    point.x += dx;
    point.y += dy;
    CGEventRef move = CGEventCreateMouseEvent(NULL, kCGEventMouseMoved, point, kCGMouseButtonLeft);
    if (!move) return;
    if (check) puts("Mouse move");
    else CGEventPost(kCGHIDEventTap, move);
    CFRelease(move);
}

int main(int argc, char **argv) {
    BOOL check = argc == 2 && !strcmp(argv[1], "--check");
    BOOL dryRun = argc == 2 && !strcmp(argv[1], "--dry-run");
    if (argc != 1 && !check && !dryRun) return 2;
    if (!AXIsProcessTrusted() || !CGPreflightPostEventAccess()) {
        puts("Accessibility permission required");
        return 1;
    }
    if (check) {
        @autoreleasepool {
            BOOL ready = focusedDevin() > 0;
            puts(ready ? "Ready" : "Devin is not focused");
            return ready ? 0 : 1;
        }
    }
    char line[80], action[16], extra;
    long long timeMs;
    while (fgets(line, sizeof(line), stdin)) {
        @autoreleasepool {
            double dx, dy;
            if (sscanf(line, "%lld %15s %lf %lf %c", &timeMs, action, &dx, &dy, &extra) == 4 &&
                !strcmp(action, "move")) {
                movePointer(timeMs, dx, dy, dryRun);
                continue;
            }
            if (sscanf(line, "%lld %15s %c", &timeMs, action, &extra) != 2) return 2;
            puts(press(action, timeMs, dryRun));
            fflush(stdout);
        }
    }
}
