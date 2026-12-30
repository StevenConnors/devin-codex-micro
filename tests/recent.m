#import <Cocoa/Cocoa.h>
#import <ApplicationServices/ApplicationServices.h>
#include <assert.h>

// Exercise the real row reader against dictionaries instead of a running Desktop.
static AXError readAttribute(AXUIElementRef node, CFStringRef name, CFTypeRef *result) {
    NSDictionary *attributes = (__bridge NSDictionary *)node;
    *result = CFBridgingRetain([attributes objectForKey:(__bridge NSString *)name]);
    return kAXErrorSuccess;
}
#define AXUIElementCopyAttributeValue readAttribute
#define main recentMain
#include "../extension/recent.m"
#undef main
#undef AXUIElementCopyAttributeValue

static id text(NSString *value) {
    return @{@"AXRole": @"AXStaticText", @"AXValue": value};
}

static void checkState(NSString *title, NSArray *badges, NSString *expected) {
    id link = @{@"AXRole": @"AXLink", @"AXDescription": title};
    NSArray *children = [@[link, text(title)] arrayByAddingObjectsFromArray:badges];
    NSString *state = sidebarState(children, link);
    if (![state isEqual:expected]) NSLog(@"%@ → %@, expected %@", children, state, expected);
    assert([state isEqual:expected]);
}

int main(void) {
    @autoreleasepool {
        CGRect clip = CGRectMake(0, 0, 200, 100);
        id active = @{@"AXRole": @"AXLink", @"AXDOMClassList": @[@"inset-0"],
                      @"AXPosition": CFBridgingRelease(AXValueCreate(kAXValueCGPointType, &clip.origin)),
                      @"AXSize": CFBridgingRelease(AXValueCreate(kAXValueCGSizeType, &clip.size)),
                      @"AXARIACurrent": @"page", @"AXURL": [NSURL URLWithString:@"https://example.org/sessions/abc"]};
        id row = @{@"AXDOMClassList": @[@"group/button"], @"AXChildren": @[active]};
        id hidden = @{@"AXDOMClassList": @[@"grid-rows-[0fr]"], @"AXChildren": @[row]};
        id inactive = @{@"AXDOMClassList": @[@"group/button"], @"AXChildren":
                            @[@{@"AXRole": @"AXLink", @"AXDOMClassList": @[@"inset-0", @"active"]}]};
        NSMutableDictionary *other = [active mutableCopy];
        other[@"AXURL"] = [NSURL URLWithString:@"https://example.org/sessions/def"];
        id conflict = @{@"AXDOMClassList": @[@"group/button"], @"AXChildren": @[active, other]};
        assert([currentSession(@{@"AXChildren": (@[inactive, hidden])}, clip) isEqual:@""]);
        assert(!currentSession(@{@"AXChildren": (@[inactive, hidden, active])}, clip));
        assert(!currentSession(conflict, clip));
        assert(!currentSession(row, CGRectOffset(clip, 0, 200)));
        assert([currentSession(@{@"AXChildren": (@[row, row])}, clip) isEqual:@"abc"]);
        NSArray *links = @[inactive, inactive, inactive, inactive, inactive, inactive, row];
        assert([currentSession(@{@"AXChildren": links}, clip) isEqual:@"abc"]);
        id pr = @{@"AXRole": @"AXLink", @"AXDOMClassList": @[@"text-green"],
                  @"AXDescription": @"Open pull request #42"};
        id draft = @{@"AXRole": @"AXPopUpButton", @"AXDOMClassList": @[@"text-green"],
                     @"AXDescription": @"Open pull request #42 (draft)"};
        checkState(@"Chat", @[pr, text(@"Working")], @"review");
        checkState(@"Chat", @[text(@"Finished"), pr], @"review");
        checkState(@"Chat", @[text(@"Finished"), draft], @"unread");
        checkState(@"Chat", @[draft], @"assigned");
        NSMutableDictionary *review = [pr mutableCopy];
        [review setObject:@"Action required: Review PR" forKey:@"AXHelp"];
        checkState(@"Chat", @[review], @"waiting");
        for (NSString *label in @[@"Waiting for approval", @"Waiting for MCP authentication",
                @"Devin is waiting for your input", @"Devin has stopped and is waiting for your input",
                @"Action required", @"Action required: Review changes", @"Devin is awaiting instructions",
                @"Devin needs your attention", @"Devin is waiting for your input to proceed.",
                @"Waiting for your input", @"Approve session", @"Approve sessions", @"Approve skill",
                @"Approve workflow", @"Waiting for response", @"Blocked", @"Needs you",
                @"Devin is awaiting your response", @"Awaiting instructions", @"Review PR"]) {
            checkState(@"Chat", @[pr, text(label), text(@"Working")], @"waiting");
            checkState(@"Chat", @[text(label), text(@"Error"), pr], @"waiting");
            checkState(label, @[], @"assigned");
        }
        id image = @{@"AXRole": @"AXImage", @"AXDescription": @"Action required"};
        id group = @{@"AXRole": @"AXGroup", @"AXChildren": @[image]};
        checkState(@"Chat", @[group], @"waiting");
        checkState(@"Chat", @[@{@"AXRole": @"AXGroup", @"AXDOMClassList": @[@"group/button"],
                           @"AXChildren": @[image]}], @"assigned");
        checkState(@"Chat", @[@{@"AXRole": @"AXImage", @"AXDOMClassList": @[@"text-orange"],
                           @"AXDescription": @"Archived"}], @"assigned");
        for (NSString *label in @[@"Working", @"Working (~2m left)", @"Waiting for Devin sessions",
                                  @"Waiting for CI", @"Waiting for a machine",
                                  @"Devin is waiting for tests"]) {
            checkState(@"Chat", @[text(label)], @"working");
            checkState(label, @[], @"assigned");
        }
        for (NSString *label in @[@"Finished working", @"Finished", @"Unread"])
            checkState(@"Chat", @[text(label)], @"unread");
        for (NSString *label in @[@"PR is ready", @"Stack is ready"])
            checkState(@"Chat", @[text(label)], @"review");
        checkState(@"Chat", @[text(@"Unread"), text(@"Working")], @"working");
        for (NSString *label in @[@"Error", @"Failed", @"Environment crashed", @"Crashed"])
            checkState(@"Chat", @[text(label), text(@"Working")], @"error");
        checkState(@"Failed", @[text(@"Idle")], @"assigned");
        checkState(@"Chat", @[text(@"Action required in title matching code")], @"assigned");
        puts("Recent status matcher passed");
    }
}
